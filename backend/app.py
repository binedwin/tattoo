import os
import uuid
import time
import random
import string
import sqlite3
import json
from datetime import datetime, timedelta
from flask import Flask, request, jsonify, send_file, render_template, redirect, url_for, abort, after_this_request, make_response
from flask_cors import CORS
from werkzeug.utils import secure_filename
from merge_system import MergeSystem
from utils import get_output_filename
from inference_unified import(
    EnhancedResNet, 
    FaceDetector,
    setup_inference_man,
    setup_inference_woman,
    predict_animal
)
from face_analyzer import FaceAnalyzer
import cv2
import qrcode
from io import BytesIO
import numpy as np
import re
import glob

app = Flask(__name__)

# CORS 설정 강화
CORS(app, 
    resources={r"/*": {
        "origins": ["https://your-frontend-domain.com", "http://localhost:5173", "*"],  # 프론트엔드 도메인 추가
        "allow_headers": [
            "Content-Type", 
            "Authorization", 
            "X-Requested-With",
            "Accept"
        ],
        "methods": ["GET", "POST", "OPTIONS"],
        "max_age": 3600
    }},
    supports_credentials=True
)

# 헤더 직접 설정을 위한 after_request 함수
@app.after_request
def add_cors_headers(response):
    response.headers.add('Access-Control-Allow-Origin', '*')
    response.headers.add('Access-Control-Allow-Headers', 'Content-Type,Authorization,X-Requested-With,Accept')
    response.headers.add('Access-Control-Allow-Methods', 'GET,POST,OPTIONS')
    response.headers.add('Access-Control-Max-Age', '3600')
    return response

# OPTIONS 메서드 전역 처리
@app.route('/', defaults={'path': ''}, methods=['OPTIONS'])
@app.route('/<path:path>', methods=['OPTIONS'])
def handle_options(path):
    return '', 204

# 파일 업로드 설정
UPLOAD_FOLDER = 'uploads'
OUTPUT_FOLDER = 'output'
SHARE_FOLDER = 'shares'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}
EXPIRE_HOURS = 1  # 파일 만료 시간 (시간)

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(OUTPUT_FOLDER, exist_ok=True)
os.makedirs(SHARE_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# 데이터베이스 초기화
def init_db():
    conn = sqlite3.connect('tattoo_shares.db')
    cursor = conn.cursor()
    
    # 기본 테이블 생성
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS shares (
        token TEXT PRIMARY KEY,
        display_path TEXT,
        tattoo_paths TEXT,
        lettering_path TEXT,
        created_at INTEGER,
        expires_at INTEGER
    )
    ''')
    
    # style 컬럼이 존재하는지 확인
    try:
        cursor.execute("SELECT style FROM shares LIMIT 1")
    except sqlite3.OperationalError:
        # style 컬럼이 없으면 추가
        print("style 컬럼이 없어 테이블에 추가합니다.")
        try:
            cursor.execute("ALTER TABLE shares ADD COLUMN style TEXT DEFAULT 'simple'")
            conn.commit()
            print("style 컬럼이 성공적으로 추가되었습니다.")
        except sqlite3.Error as e:
            print(f"style 컬럼 추가 중 오류 발생: {e}")
    
    conn.commit()
    conn.close()

# 앱 시작 시 DB 초기화
init_db()

# 만료된 파일 정리 함수
def clean_expired_shares():
    print("만료된 데이터 정리 시작...")
    conn = sqlite3.connect('tattoo_shares.db')
    cursor = conn.cursor()
    
    try:
        now = int(time.time())
        # 만료 시간 계산 (1시간 전)
        expiry_time = now - (EXPIRE_HOURS * 3600)
        
        # 1. 만료된 공유 레코드 삭제
        cursor.execute("SELECT token FROM shares WHERE expires_at < ?", (now,))
        expired_tokens = cursor.fetchall()
        
        # 만료된 레코드 삭제
        cursor.execute("DELETE FROM shares WHERE expires_at < ?", (now,))
        conn.commit()
        
        # 관련 QR 코드 이미지 삭제
        for (token,) in expired_tokens:
            qr_path = os.path.join(SHARE_FOLDER, f"{token}_qr.png")
            if os.path.exists(qr_path):
                os.remove(qr_path)
                print(f"만료된 QR 코드 삭제: {qr_path}")
                
        # 2. output 폴더 내 오래된 파일 정리
        clean_expired_files(OUTPUT_FOLDER, expiry_time)
        
        # 3. uploads 폴더 내 오래된 파일 정리
        clean_expired_files(UPLOAD_FOLDER, expiry_time)
        
    except sqlite3.Error as e:
        print(f"데이터베이스 오류: {e}")
    finally:
        conn.close()
    print("만료된 데이터 정리 완료")

def clean_expired_files(base_folder, expiry_time):
    """지정된 폴더 내의 오래된 파일과 디렉토리를 삭제합니다."""
    print(f"{base_folder} 폴더의 만료된 파일 정리 중...")
    
    # 베이스 폴더가 존재하지 않으면 종료
    if not os.path.exists(base_folder):
        print(f"{base_folder} 폴더가 존재하지 않습니다.")
        return
    
    try:
        now = time.time()  # 현재 시간
        # 모든 파일과 디렉토리 목록 가져오기
        for item in os.listdir(base_folder):
            item_path = os.path.join(base_folder, item)
            
            # 파일 또는 디렉토리의 생성 시간과 수정 시간 확인
            item_ctime = os.path.getctime(item_path)
            item_mtime = os.path.getmtime(item_path)
            
            # 파일 나이 계산 (초 단위)
            file_age = now - item_ctime
            
            # 1시간(3600초) 이상 지난 항목 또는 만료 시간보다 오래된 항목 삭제
            if file_age >= 3600 or item_mtime < expiry_time:
                if os.path.isfile(item_path):
                    # 파일 삭제
                    os.remove(item_path)
                    print(f"만료된 파일 삭제: {item_path}, 생성 후 경과 시간: {file_age:.2f}초")
                elif os.path.isdir(item_path):
                    # 폴더의 경우 얼굴 이미지를 포함한 모든 내용물 삭제
                    try:
                        # 디렉토리와 그 내용을 모두 삭제
                        import shutil
                        shutil.rmtree(item_path)
                        print(f"만료된 디렉토리 삭제: {item_path}, 생성 후 경과 시간: {file_age:.2f}초")
                    except Exception as e:
                        print(f"디렉토리 삭제 중 오류 발생: {e}")
    except Exception as e:
        print(f"{base_folder} 폴더 정리 중 오류 발생: {e}")

# 주기적인 정리 작업을 위한 백그라운드 스레드 설정
def start_cleanup_thread():
    """백그라운드에서 주기적으로 만료된 파일을 정리하는 스레드를 시작합니다."""
    def cleanup_task():
        while True:
            try:
                print(f"정기 정리 작업 실행 중 ({datetime.now().strftime('%Y-%m-%d %H:%M:%S')})")
                clean_expired_shares()
                # 10분마다 실행 (600초)
                time.sleep(600)
            except Exception as e:
                print(f"정리 작업 중 오류 발생: {e}")
                # 오류 발생 시에도 계속 실행
                time.sleep(600)
    
    # 백그라운드 스레드 시작
    import threading
    cleanup_thread = threading.Thread(target=cleanup_task, daemon=True)
    cleanup_thread.start()
    print("백그라운드 정리 스레드가 시작되었습니다.")

# 앱 시작 시 정리 스레드 시작
start_cleanup_thread()

# 토큰 생성 함수
def generate_short_token(length=8):
    """짧은 랜덤 토큰 생성 (영문 대소문자 + 숫자)"""
    characters = string.ascii_letters + string.digits
    token = ''.join(random.choice(characters) for _ in range(length))
    
    # 현재 타임스탬프의 마지막 4자리를 추가하여 충돌 가능성 감소
    timestamp_suffix = str(int(time.time()))[-4:]
    
    return token + timestamp_suffix

# 파일 확장자 확인 함수
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# QR 코드 생성 함수
def generate_qr_code(url, output_path=None):
    """URL에 대한 QR 코드 생성"""
    qr = qrcode.QRCode(
        version=6,  # 더 많은 데이터를 담을 수 있는 버전으로 변경
        error_correction=qrcode.constants.ERROR_CORRECT_H,  # 높은 오류 수정 레벨
        box_size=20,  # 더 큰 박스 사이즈
        border=4,
    )
    qr.add_data(url)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    
    if output_path:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        img.save(output_path)
        print(f"QR 코드가 {output_path}에 생성되었습니다.")
        return output_path
    
    return img

# 공유 레코드 생성 함수
def create_share_record(display_path, tattoo_paths, lettering_path=None, style="simple", base_url=None):
    token = generate_short_token()
    now = int(time.time())
    expires_at = now + (EXPIRE_HOURS * 3600)
    
    # 리스트를 문자열로 변환
    tattoo_paths_str = ';'.join(tattoo_paths) if isinstance(tattoo_paths, list) else tattoo_paths
    
    conn = sqlite3.connect('tattoo_shares.db')
    cursor = conn.cursor()
    
    try:
        cursor.execute(
            "INSERT INTO shares (token, display_path, tattoo_paths, lettering_path, style, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (token, display_path, tattoo_paths_str, lettering_path, style, now, expires_at)
        )
        conn.commit()
    except sqlite3.Error as e:
        print(f"데이터베이스 오류: {e}")
        return None
    finally:
        conn.close()
    
    # QR 코드 생성
    # 기본적으로 request.host_url을 사용하지만, base_url이 제공되면 그것을 사용
    if base_url:
        # base_url의 끝에 '/'가 없으면 추가
        if not base_url.endswith('/'):
            base_url += '/'
        share_url = f"{base_url}share/{token}"
    else:
        share_url = f"{request.host_url}share/{token}"
    
    qr_path = os.path.join(SHARE_FOLDER, f"{token}_qr.png")
    generate_qr_code(share_url, qr_path)
    
    return {
        "token": token,
        "share_url": share_url,
        "qr_path": qr_path,
        "expires_at": expires_at
    }

# 공유 레코드 조회 함수
def get_share_record(token):
    conn = sqlite3.connect('tattoo_shares.db')
    cursor = conn.cursor()
    
    try:
        cursor.execute("SELECT display_path, tattoo_paths, lettering_path, style, expires_at FROM shares WHERE token = ?", (token,))
        record = cursor.fetchone()
        
        if not record:
            return None
        
        display_path, tattoo_paths_str, lettering_path, style, expires_at = record
        
        # 만료 여부 확인
        if int(time.time()) > expires_at:
            return None
        
        # 문자열을 리스트로 변환
        tattoo_paths = tattoo_paths_str.split(';') if tattoo_paths_str else []
        
        return {
            "display_path": display_path,
            "tattoo_paths": tattoo_paths,
            "lettering_path": lettering_path,
            "style": style,
            "expires_at": expires_at
        }
    except sqlite3.Error as e:
        print(f"데이터베이스 오류: {e}")
        return None
    finally:
        conn.close()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/health')
def health_check():
    """상태 확인용 엔드포인트"""
    print("health 엔드포인트 호출됨!")
    return jsonify({"status": "ok"})

@app.route('/api/generate-tattoo', methods=['POST'])
def generate_tattoo():
    """타투 생성 API 엔드포인트"""
    print("===== 타투 생성 요청 받음 =====")
    
    # 요청 헤더 출력
    print("요청 헤더:")
    for header, value in request.headers:
        print(f"  {header}: {value}")
        
    try:
        # 주기적으로 만료된 공유 파일 정리
        clean_expired_shares()
        
        # 필수 파라미터 확인
        if 'image' not in request.files:
            print("이미지 파일 없음")
            return jsonify({"success": False, "error": "이미지 파일이 필요합니다"}), 400
        
        if 'gender' not in request.form:
            print("성별 정보 없음")
            return jsonify({"success": False, "error": "성별이 필요합니다"}), 400
        
        file = request.files['image']
        gender = request.form['gender']
        
        # 스타일 옵션 처리 (기본값은 'simple')
        style = request.form.get('style', 'simple').lower()
        
        print(f"요청 정보: 성별={gender}, 스타일={style}, 파일명={file.filename}")
        
        # 스타일 유효성 검사
        valid_styles = ['cute', 'pretty', 'simple', 'chic']
        if style not in valid_styles:
            print(f"유효하지 않은 스타일: {style}")
            print(f"지원되지 않는 스타일: {style}. 기본값 'simple'으로 설정합니다.")
            style = 'simple'
        
        # 성별 유효성 검사
        if gender not in ['male', 'female']:
            return jsonify({"success": False, "error": "성별은 'male' 또는 'female'이어야 합니다"}), 400
        
        # 파일 유효성 검사
        if file.filename == '':
            return jsonify({"success": False, "error": "선택된 파일이 없습니다"}), 400
        
        if not allowed_file(file.filename):
            return jsonify({"success": False, "error": "허용되지 않는 파일 형식입니다"}), 400
        
        # 파일 저장
        filename = f"{uuid.uuid4()}.{file.filename.rsplit('.', 1)[1].lower()}"
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)
        
        # 파일 생성 시간 기록 (1시간 후 자동 삭제를 위한 시간 속성 설정)
        record_file_creation(file_path)
        
        # 동물 타입 자동 감지
        detected_animal, confidence, detected_features, face_img_path = detect_animal_type(
            file_path, gender
        )
        
        # 얼굴 이미지 파일 생성 시간 기록
        if face_img_path and os.path.exists(face_img_path):
            record_file_creation(face_img_path)
        
        # 통합 시스템 초기화
        system = MergeSystem()
        
        # 이미지 처리 및 타투 생성
        final_animal_type, facial_features, face_crop_path, tattoo_paths, display_path, lettering_path = system.process_image(
            image_path=file_path,
            animal_type=detected_animal,
            gender=gender,
            output_file=None,
            prompt_model="gemini-2.5-flash",
            style=style
        )
        
        # 생성된 모든 결과 파일의 생성 시간 기록
        if face_crop_path and os.path.exists(face_crop_path):
            record_file_creation(face_crop_path)
            
        if display_path and os.path.exists(display_path):
            record_file_creation(display_path)
            
        if lettering_path and os.path.exists(lettering_path):
            record_file_creation(lettering_path)
            
        for path in tattoo_paths:
            if os.path.exists(path):
                record_file_creation(path)
        
        # 공유 레코드 생성 및 QR 코드 생성
        share_info = None
        if tattoo_paths:
            share_info = create_share_record(
                display_path=display_path,
                tattoo_paths=tattoo_paths,
                lettering_path=lettering_path,
                style=style
            )
        
        # 최종 결과 이미지 경로를 상대 경로로 변환
        if tattoo_paths:
            # 결과 이미지 경로를 상대 경로로 변환
            relative_paths = [os.path.relpath(path, 'output') for path in tattoo_paths]
            relative_display_path = os.path.relpath(display_path, 'output') if display_path else None
            relative_lettering_path = os.path.relpath(lettering_path, 'output') if lettering_path and os.path.exists(lettering_path) else None
            
            # 라틴어 문구 정보 가져오기
            latin_phrase, latin_info = get_latin_info_for_share(relative_lettering_path, tattoo_paths, display_path)
            
            # 공유 URL 및 QR 코드 정보 추가
            share_data = {}
            if share_info:
                share_data = {
                    "share_url": share_info["share_url"],
                    "qr_code": os.path.relpath(share_info["qr_path"], 'shares'),
                    "expires_at": datetime.fromtimestamp(share_info["expires_at"]).strftime('%Y-%m-%d %H:%M:%S')
                }
                
                # QR 코드 이미지 생성 시간 기록
                if os.path.exists(share_info["qr_path"]):
                    record_file_creation(share_info["qr_path"])
            
            return jsonify({
                "success": True,
                "animal_type": final_animal_type,
                "confidence": confidence,
                "tattoo_images": relative_paths,
                "display_image": relative_display_path,
                "lettering_image": relative_lettering_path,
                "latin_phrase": latin_phrase,
                "latin_info": latin_info,
                **share_data
            })
        else:
            return jsonify({"success": False, "error": "타투 생성에 실패했습니다"}), 500
    
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/images/<path:filename>')
def serve_image(filename):
    # output 디렉토리에서 이미지 검색
    output_dir = 'output'
    image_path = os.path.join(output_dir, filename)
    
    if os.path.exists(image_path):
        return send_file(image_path)
    else:
        # UUID 디렉토리 내에서도 검색
        uuid_dir = filename.split('_')[0]  # UUID 부분 추출
        uuid_path = os.path.join(output_dir, uuid_dir, filename)
        if os.path.exists(uuid_path):
            return send_file(uuid_path)
        else:
            # shares 디렉토리에서도 검색
            share_path = os.path.join(SHARE_FOLDER, filename)
            if os.path.exists(share_path):
                return send_file(share_path)
            else:
                return jsonify({"error": "이미지를 찾을 수 없습니다"}), 404

@app.route('/api/analyze-animal', methods=['POST'])
def analyze_animal():
    """동물 이미지 분석 API"""
    try:
        # 이미지 파일 확인
        if 'image' not in request.files:
            return jsonify({"success": False, "error": "이미지 파일이 전송되지 않았습니다"}), 400
        
        file = request.files['image']
        if file.filename == '':
            return jsonify({"success": False, "error": "파일이 선택되지 않았습니다"}), 400
            
        if not allowed_file(file.filename):
            return jsonify({"success": False, "error": "허용되지 않는 파일 형식입니다"}), 400
        
        # 파일 저장
        filename = secure_filename(str(uuid.uuid4()) + '_' + file.filename)
        file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(file_path)
        
        # 파일 생성 시간 기록 (1시간 후 자동 삭제를 위한 시간 속성 설정)
        record_file_creation(file_path)
        
        # 동물 타입 자동 감지 (성별 정보는 기본값으로 설정)
        gender = request.form.get('gender', 'male')
        detected_animal, confidence, detected_features, face_img_path = detect_animal_type(
            file_path, gender
        )
        
        # 얼굴 이미지 파일 생성 시간 기록
        if face_img_path and os.path.exists(face_img_path):
            record_file_creation(face_img_path)
        
        # 얼굴 이미지 상대 경로 변환
        face_img_relative_path = None
        if face_img_path:
            face_img_relative_path = os.path.relpath(face_img_path, 'output')
        
        # 결과 반환
        if detected_animal:
            return jsonify({
                "success": True,
                "animal_type": detected_animal,
                "confidence": float(confidence),
                "face_image": face_img_relative_path,
                "animal_ranking": get_top_animal_predictions(gender)
            })
        else:
            return jsonify({"success": False, "error": "동물 타입을 감지할 수 없습니다"}), 400
            
    except Exception as e:
        print(f"동물 분석 오류: {str(e)}")
        return jsonify({"success": False, "error": str(e)}), 500

# 동물 순위 조회 함수
def get_top_animal_predictions(gender):
    """성별에 따른 동물 예측 순위를 반환합니다."""
    # 각 성별에 대한 기본 동물 순위
    animal_rankings = {
        "male": [
            {"type": "lion", "name": "사자", "description": "강인함과 리더십이 돋보이는 야생의 왕자"},
            {"type": "wolf", "name": "늑대", "description": "지혜롭고 단호한 카리스마를 지닌 군계일학"},
            {"type": "tiger", "name": "호랑이", "description": "용맹하고 결단력 있는 행동파"},
            {"type": "bear", "name": "곰", "description": "따뜻한 마음을 품은 강인한 수호자"},
            {"type": "fox", "name": "여우", "description": "영리하고 재치 있는 매력의 소유자"}
        ],
        "female": [
            {"type": "cat", "name": "고양이", "description": "우아하고 섬세한 독립적인 매력의 소유자"},
            {"type": "deer", "name": "사슴", "description": "맑고 순수한 영혼을 지닌 그레이스"},
            {"type": "rabbit", "name": "토끼", "description": "귀엽고 사랑스러운 에너지가 넘치는 친근한 매력"},
            {"type": "fox", "name": "여우", "description": "영리하고 매혹적인 지성미의 대명사"},
            {"type": "puppy", "name": "강아지", "description": "충실하고 다정다감한 긍정 에너지의 원천"}
        ]
    }
    
    return animal_rankings.get(gender, animal_rankings["male"])

@app.route('/share/<token>')
def view_shared_tattoo(token):
    # 프론트엔드 URL - 프론트엔드로 리디렉션합니다
    frontend_url = f"https://aitattoo.r-e.kr:5173/#/share/{token}"
    
    # 사용자를 프론트엔드 URL로 리디렉션합니다
    # return redirect(frontend_url)
    
    # 기존 코드 주석 처리 해제하여 백엔드 템플릿 사용
    # 공유 레코드 조회
    share = get_share_record(token)
    
    if not share:
        abort(404)  # 404 에러 반환
    
    # 데이터 준비
    display_img = os.path.relpath(share["display_path"], 'output') if share["display_path"] else None
    tattoo_imgs = [os.path.relpath(path, 'output') for path in share["tattoo_paths"]]
    lettering_img = os.path.relpath(share["lettering_path"], 'output') if share["lettering_path"] else None
    style = share.get("style", "simple")
    
    # 원본 이미지 경로 추론 시도
    original_img = None
    # 먼저 original_path 필드가 있는지 확인
    try:
        original_img = os.path.relpath(share.get("original_path"), 'output') if share.get("original_path") else None
    except:
        pass
    
    # original_path 필드가 없거나 값이 없는 경우 디렉토리에서 추론 시도
    if not original_img and display_img:
        # 파일 이름에서 패턴을 찾아 원본 이미지 경로 추론
        display_path = os.path.join('output', display_img)
        dir_name = os.path.dirname(display_path)
        if os.path.exists(dir_name):
            # 원본 이미지는 보통 "original" 또는 "input"이라는 이름이 포함됨
            potential_originals = [f for f in os.listdir(dir_name) 
                                 if "original" in f.lower() or 
                                    "input" in f.lower() or 
                                    "user_image" in f.lower()]
            if potential_originals:
                # 첫 번째 후보 사용
                original_img_path = os.path.join(dir_name, potential_originals[0])
                original_img = os.path.relpath(original_img_path, 'output')
                print(f"원본 이미지 경로 추론됨: {original_img}")
    
    # 스타일 이름 변환
    style_names = {
        "simple": "심플하게",
        "cute": "귀엽게",
        "pretty": "예쁘게",
        "chic": "시크하게"
    }
    style_name = style_names.get(style, "심플하게")
    
    # 라틴어 문구 정보 찾기
    latin_phrase, latin_info = get_latin_info_for_share(lettering_img, tattoo_imgs, display_img)
    
    # 만료 시간 계산
    expires_at = datetime.fromtimestamp(share["expires_at"])
    remaining = expires_at - datetime.now()
    hours, remainder = divmod(remaining.seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    time_remaining = f"{hours}시간 {minutes}분 {seconds}초"
    
    # 공유 페이지 렌더링
    return render_template(
        'share.html',
        display_image=display_img,
        original_image=original_img,  # 원본 이미지 경로 추가
        tattoo_images=tattoo_imgs,
        lettering_image=lettering_img,
        style=style,
        style_name=style_name,
        latin_phrase=latin_phrase,  # 라틴어 문구 추가
        latin_info=latin_info,      # 라틴어 설명 추가
        time_remaining=time_remaining,
        expires_at=expires_at.strftime('%Y-%m-%d %H:%M:%S')
    )

def get_latin_info_for_share(lettering_img, tattoo_imgs=None, display_img=None):
    """
    라틴어 정보 파일을 찾아서 라틴어 문구와 설명을 반환합니다.
    
    Args:
        lettering_img: 레터링 이미지 경로
        tattoo_imgs: 타투 이미지 경로 목록 (기본값: None)
        display_img: 전시용 이미지 경로 (기본값: None)
    
    Returns:
        tuple: (라틴어 문구, 라틴어 설명)
    """
    # 기본값 설정
    latin_phrase = None
    latin_info = None
    
    if not lettering_img:
        return "error", "error"
    
    # 경로에서 동물 타입 추출
    animal_type = None
    if lettering_img:
        parts = lettering_img.split('_')
        for part in parts:
            if part.lower() in ['cat', 'dog', 'rabbit', 'fox', 'deer', 'lion', 'tiger', 'bear', 'wolf', 'puppy']:
                animal_type = part.lower()
                break
    
    # 동물 타입을 찾지 못했을 경우 display_img에서 시도
    if not animal_type and display_img:
        for animal in ['cat', 'dog', 'rabbit', 'fox', 'deer', 'lion', 'tiger', 'bear', 'wolf', 'puppy']:
            if animal in display_img.lower():
                animal_type = animal
                break
    
    # 기본값 설정
    if not animal_type:
        animal_type = "animal"
    
    try:
        # UUID 추출 시도
        uuid_pattern = None
        all_paths = [p for p in [lettering_img, display_img] + (tattoo_imgs or []) if p]
        
        for path in all_paths:
            match = re.search(r'([a-f0-9]{8}-?[a-f0-9]{4}-?[a-f0-9]{4}-?[a-f0-9]{4}-?[a-f0-9]{12})', path)
            if match:
                uuid_pattern = match.group(1)
                print(f"UUID 추출됨: {uuid_pattern}")
                break
        
        # UUID로 파일 찾기
        if uuid_pattern:
            # UUID 디렉토리
            uuid_dir = os.path.join('output', uuid_pattern)
            if os.path.exists(uuid_dir):
                # 정확한 파일 찾기
                latin_info_path = os.path.join(uuid_dir, f"{uuid_pattern}_{animal_type}_latin_info.txt")
                
                if os.path.exists(latin_info_path):
                    print(f"정확한 라틴어 정보 파일 발견: {latin_info_path}")
                    with open(latin_info_path, 'r', encoding='utf-8') as f:
                        lines = f.readlines()
                        if lines:
                            if "라틴어 문구:" in lines[0]:
                                latin_phrase = lines[0].split("라틴어 문구:")[1].strip()
                            else:
                                latin_phrase = lines[0].strip()
                            latin_info = "".join(lines[1:]).strip()
                else:
                    # 다른 라틴어 파일 찾기
                    latin_files = [f for f in os.listdir(uuid_dir) if "latin_info.txt" in f.lower()]
                    if latin_files:
                        latin_info_path = os.path.join(uuid_dir, latin_files[0])
                        print(f"대체 라틴어 정보 파일 발견: {latin_info_path}")
                        with open(latin_info_path, 'r', encoding='utf-8') as f:
                            lines = f.readlines()
                            if lines:
                                if "라틴어 문구:" in lines[0]:
                                    latin_phrase = lines[0].split("라틴어 문구:")[1].strip()
                                else:
                                    latin_phrase = lines[0].strip()
                                latin_info = "".join(lines[1:]).strip()
        
        # 기본 디렉토리에서 찾기
        if not latin_phrase:
            dir_name = os.path.dirname(os.path.join('output', lettering_img))
            if os.path.exists(dir_name):
                latin_files = [f for f in os.listdir(dir_name) if "latin_info.txt" in f.lower()]
                if latin_files:
                    latin_info_path = os.path.join(dir_name, latin_files[0])
                    print(f"디렉토리에서 라틴어 정보 파일 발견: {latin_info_path}")
                    with open(latin_info_path, 'r', encoding='utf-8') as f:
                        lines = f.readlines()
                        if lines:
                            if "라틴어 문구:" in lines[0]:
                                latin_phrase = lines[0].split("라틴어 문구:")[1].strip()
                            else:
                                latin_phrase = lines[0].strip()
                            latin_info = "".join(lines[1:]).strip()
    
    except Exception as e:
        print(f"라틴어 정보 파일 처리 오류: {e}")
        import traceback
        traceback.print_exc()
    
    # 파일을 못 찾았을 경우
    if not latin_phrase:
        latin_phrase = "error"
        latin_info = "error"
        print("라틴어 정보 파일을 찾지 못해 기본값 사용")
    
    return latin_phrase, latin_info

def detect_animal_type(image_path, gender):
    """이미지에서 얼굴을 감지하고 동물 타입을 예측합니다."""
    print(f"얼굴 분석 기반 동물 타입 예측 중: {image_path}")
    
    # 출력 디렉토리 설정
    base_name = os.path.basename(image_path)
    name, _ = os.path.splitext(base_name)
    temp_dir = os.path.join("output", name, "face_analysis")
    os.makedirs(temp_dir, exist_ok=True)
    
    # 얼굴 감지
    face_detector = FaceDetector()
    face_image, face_features, _ = face_detector.detect_face(
        image_path, temp_dir, save_results=True
    )
    
    if face_image is None:
        print("얼굴 감지에 실패했습니다. 동물 타입을 판단할 수 없습니다.")
        return None, 0.0, None, None
    
    # 얼굴 이미지 저장
    face_path = os.path.join(temp_dir, f"{name}_face.jpg")
    if not os.path.exists(face_path):
        cv2.imwrite(face_path, face_image)
    
    # 딥러닝 모델로 동물상 예측
    animal_type, confidence, top3 = predict_animal(face_image, gender)
    print("\n가장 닮은 동물 TOP 3:")
    for animal, conf in top3:
        print(f"  {animal}: {conf:.2f}")
    
    return animal_type, confidence, face_features, face_path

@app.route('/api/create-share', methods=['POST'])
def api_create_share():
    """공유 레코드 생성 API"""
    try:
        data = request.json
        display_path = data.get('display_path')
        tattoo_paths = data.get('tattoo_paths', [])
        lettering_path = data.get('lettering_path')
        style = data.get('style', 'simple')
        original_path = data.get('original_path')  # 원본 이미지 경로 추가 지원
        
        # 공유 레코드 생성
        token = generate_short_token()
        now = int(time.time())
        expires_at = now + (EXPIRE_HOURS * 3600)
        
        # 리스트를 문자열로 변환
        tattoo_paths_str = ';'.join(tattoo_paths) if isinstance(tattoo_paths, list) else tattoo_paths
        
        conn = sqlite3.connect('tattoo_shares.db')
        cursor = conn.cursor()
        
        try:
            # 원본 이미지 경로가 있는 경우 새 컬럼 확인 및 추가
            if original_path:
                try:
                    # original_path 컬럼이 있는지 확인
                    cursor.execute("SELECT original_path FROM shares LIMIT 1")
                except sqlite3.OperationalError:
                    # 컬럼이 없으면 추가
                    cursor.execute("ALTER TABLE shares ADD COLUMN original_path TEXT")
                    conn.commit()
                    print("original_path 컬럼이 테이블에 추가되었습니다.")
                
                # 원본 이미지 경로가 있는 경우 해당 경로도 저장
                cursor.execute(
                    "INSERT INTO shares (token, display_path, tattoo_paths, lettering_path, style, original_path, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (token, display_path, tattoo_paths_str, lettering_path, style, original_path, now, expires_at)
                )
            else:
                # 기존 방식대로 저장
                cursor.execute(
                    "INSERT INTO shares (token, display_path, tattoo_paths, lettering_path, style, created_at, expires_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (token, display_path, tattoo_paths_str, lettering_path, style, now, expires_at)
                )
            conn.commit()
        except sqlite3.Error as e:
            print(f"데이터베이스 오류: {e}")
            return jsonify({"success": False, "error": "공유 레코드 생성 실패"}), 500
        finally:
            conn.close()
        
        # QR 코드 생성을 위한 공유 URL
        # 클라이언트에서 전달된 base_url이 있는 경우 그것을 사용
        if data.get('base_url'):
            base_url = data.get('base_url')
            if not base_url.endswith('/'):
                base_url += '/'
            share_url = f"{base_url}share/{token}"
        else:
            share_url = f"{request.host_url}share/{token}"
        
        # QR 코드 이미지 생성 및 저장
        qr_filename = f"{token}_qr.png"
        qr_path = os.path.join(SHARE_FOLDER, qr_filename)
        generate_qr_code(share_url, qr_path)
        
        # 상대 경로만 반환하여 프론트엔드에서 처리하게 함
        return jsonify({
            "success": True,
            "token": token,
            "share_url": share_url,
            "qr_filename": qr_filename,  # 파일명만 반환
            "expires_at": expires_at
        })
    
    except Exception as e:
        print(f"공유 레코드 생성 오류: {str(e)}")
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/api/share/<token>', methods=['GET'])
def api_get_shared_tattoo(token):
    """공유 레코드 조회 API"""
    share = get_share_record(token)
    
    if not share:
        return jsonify({"success": False, "error": "공유 정보를 찾을 수 없거나 만료되었습니다"}), 404
    
    # 데이터 준비
    display_img = os.path.relpath(share["display_path"], 'output') if share["display_path"] else None
    tattoo_imgs = [os.path.relpath(path, 'output') for path in share["tattoo_paths"]]
    lettering_img = os.path.relpath(share["lettering_path"], 'output') if share["lettering_path"] else None
    style = share.get("style", "simple")
    
    # 원본 이미지 경로 추론 시도
    original_img = None
    if display_img:
        # 파일 이름에서 패턴을 찾아 원본 이미지 경로 추론
        display_path = os.path.join('output', display_img)
        dir_name = os.path.dirname(display_path)
        if os.path.exists(dir_name):
            # 원본 이미지는 보통 "original" 또는 "input"이라는 이름이 포함됨
            potential_originals = [f for f in os.listdir(dir_name) 
                                 if "original" in f.lower() or 
                                    "input" in f.lower() or 
                                    "user_image" in f.lower()]
            if potential_originals:
                # 첫 번째 후보 사용
                original_img_path = os.path.join(dir_name, potential_originals[0])
                original_img = os.path.relpath(original_img_path, 'output')
                print(f"원본 이미지 경로 추론됨: {original_img}")
    
    # 스타일 이름 변환
    style_names = {
        "simple": "심플하게",
        "cute": "귀엽게",
        "pretty": "예쁘게",
        "chic": "시크하게"
    }
    style_name = style_names.get(style, "심플하게")
    
    # 라틴어 문구 정보 찾기
    latin_phrase, latin_info = get_latin_info_for_share(lettering_img, tattoo_imgs, display_img)
    
    # 만료 시간 계산
    expires_at = datetime.fromtimestamp(share["expires_at"])
    remaining = expires_at - datetime.now()
    hours, remainder = divmod(remaining.seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    
    return jsonify({
        "success": True,
        "display_image": display_img,
        "original_image": original_img,  # 원본 이미지 경로 추가
        "tattoo_images": tattoo_imgs,
        "lettering_image": lettering_img,
        "style": style,
        "style_name": style_name,
        "latin_phrase": latin_phrase,  # 라틴어 문구 추가
        "latin_info": latin_info,      # 라틴어 설명 추가
        "expires_at": expires_at,
        "time_remaining": {
            "hours": hours,
            "minutes": minutes,
            "seconds": seconds
        }
    })

@app.route('/api/post-process-tattoo', methods=['POST'])
def post_process_tattoo():
    """타투 도안 이미지 후처리 API 엔드포인트 - 1:1 비율로 여백만 제거"""
    try:
        # 필수 파라미터 확인
        data = request.json
        if not data:
            return jsonify({"success": False, "error": "요청 데이터가 필요합니다"}), 400
            
        if 'image_path' not in data:
            return jsonify({"success": False, "error": "이미지 경로가 필요합니다"}), 400
            
        # 이미지 경로와 처리 옵션
        image_path = data['image_path']
        full_path = os.path.join('output', image_path)
        
        if not os.path.exists(full_path):
            return jsonify({"success": False, "error": "지정된 이미지를 찾을 수 없습니다"}), 404
        
        # 후처리 옵션 파싱
        options = data.get('options', {})
        
        # 이미지 로드
        image = cv2.imread(full_path)
        if image is None:
            return jsonify({"success": False, "error": "이미지 로드에 실패했습니다"}), 500
        
        # 결과 이미지 경로 생성
        filename, ext = os.path.splitext(full_path)
        processed_path = f"{filename}_processed{ext}"
        
        # 타투 도안 이미지를 1:1 비율로 변환 (원본 왜곡 없이 여백만 제거)
        padding = options.get('padding', 10)  # 여백 픽셀 수
        processed_image = crop_to_square(image, padding=padding)
        
        # 처리된 이미지 저장
        cv2.imwrite(processed_path, processed_image)
        
        # 파일 생성 시간 기록 (1시간 후 자동 삭제를 위한 시간 속성 설정)
        record_file_creation(processed_path)
        
        # 상대 경로 반환
        relative_path = os.path.relpath(processed_path, 'output')
        
        return jsonify({
            "success": True,
            "original_image": image_path,
            "processed_image": relative_path,
            "process": "square_crop"
        })
        
    except Exception as e:
        print(f"타투 도안 후처리 오류: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

def crop_to_square(image, padding=10):
    """
    타투 이미지를 1:1 비율의 정사각형으로 크롭합니다.
    원본 이미지 왜곡 없이 여백만 제거합니다.
    
    Args:
        image: 입력 이미지
        padding: 콘텐츠 주변에 남길 여백 픽셀
        
    Returns:
        정사각형으로 크롭된 이미지
    """
    # 흑백으로 변환
    if len(image.shape) > 2:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image.copy()
    
    # 이진화 임계값 낮추기 (더 많은 콘텐츠 감지)
    _, thresh1 = cv2.threshold(gray, 250, 255, cv2.THRESH_BINARY_INV)  # 밝은 배경, 어두운 선
    _, thresh2 = cv2.threshold(gray, 220, 255, cv2.THRESH_BINARY_INV)  # 좀더 낮은 임계값
    
    # 두 임계값 결과 합치기
    thresh = cv2.bitwise_or(thresh1, thresh2)
    
    # 작은 노이즈 제거
    kernel = np.ones((3, 3), np.uint8)
    thresh = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel, iterations=1)
    
    # 디버깅: 처리된 이진화 이미지 저장
    debug_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    debug_path = os.path.join(debug_dir, 'debug_binary.png')
    cv2.imwrite(debug_path, thresh)
    print(f"이진화 디버그 이미지 저장됨: {debug_path}")
    
    # 외곽선 찾기
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    
    print(f"감지된 윤곽선 수: {len(contours)}")
    
    if not contours:
        print("콘텐츠가 감지되지 않음, 원본 이미지 중앙을 크롭합니다.")
        h, w = image.shape[:2]
        size = min(h, w)
        start_x = (w - size) // 2
        start_y = (h - size) // 2
        return image[start_y:start_y+size, start_x:start_x+size]
    
    # 모든 콘텐츠를 포함하는 경계 상자 찾기
    x_min, y_min = image.shape[1], image.shape[0]
    x_max, y_max = 0, 0
    
    # 더 낮은 노이즈 필터링 기준 적용 (작은 콘텐츠도 포함)
    min_contour_area = 20  # 20픽셀 이상 면적의 윤곽선만 처리
    valid_contours = 0
    
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if area < min_contour_area:
            continue
            
        valid_contours += 1
        x, y, w, h = cv2.boundingRect(cnt)
        x_min = min(x_min, x)
        y_min = min(y_min, y)
        x_max = max(x_max, x + w)
        y_max = max(y_max, y + h)
    
    print(f"유효한 윤곽선 수: {valid_contours}")
    print(f"콘텐츠 경계 상자: ({x_min}, {y_min}) ~ ({x_max}, {y_max})")
    
    # 유효한 윤곽선이 없으면
    if valid_contours == 0 or x_min >= x_max or y_min >= y_max:
        print("유효한 콘텐츠가 감지되지 않음, 원본 이미지 반환")
        return image
    
    # 패딩 추가
    x_min = max(0, x_min - padding)
    y_min = max(0, y_min - padding)
    x_max = min(image.shape[1], x_max + padding)
    y_max = min(image.shape[0], y_max + padding)
    
    # 콘텐츠 영역 추출
    content_width = x_max - x_min
    content_height = y_max - y_min
    
    print(f"패딩 추가 후 크기: {content_width}x{content_height}")
    
    # 정사각형 생성을 위한 크기 계산 (더 큰 쪽을 기준으로)
    size = max(content_width, content_height)
    
    # 중앙 기준 정사각형 좌표 계산
    center_x = (x_min + x_max) // 2
    center_y = (y_min + y_max) // 2
    
    # 정사각형 경계 계산
    half_size = size // 2
    square_x_min = max(0, center_x - half_size)
    square_y_min = max(0, center_y - half_size)
    
    # 이미지 경계를 넘어가지 않도록 조정
    if square_x_min + size > image.shape[1]:
        square_x_min = image.shape[1] - size
        if square_x_min < 0:  # 이미지 너비보다 크기가 크면
            square_x_min = 0
            size = image.shape[1]  # 이미지 전체 너비 사용
    
    if square_y_min + size > image.shape[0]:
        square_y_min = image.shape[0] - size
        if square_y_min < 0:  # 이미지 높이보다 크기가 크면
            square_y_min = 0
            size = image.shape[0]  # 이미지 전체 높이 사용
    
    # 최종 크기 확인 (이미지 경계 초과 방지)
    size = min(size, image.shape[0] - square_y_min, image.shape[1] - square_x_min)
    
    print(f"최종 크롭 영역: ({square_x_min}, {square_y_min}) ~ ({square_x_min+size}, {square_y_min+size}), 크기: {size}x{size}")
    
    # 디버깅: 크롭 영역을 표시한 이미지 저장
    debug_image = image.copy()
    cv2.rectangle(debug_image, (square_x_min, square_y_min), (square_x_min+size, square_y_min+size), (0, 255, 0), 2)
    debug_crop_path = os.path.join(debug_dir, 'debug_crop_area.png')
    cv2.imwrite(debug_crop_path, debug_image)
    print(f"크롭 영역 디버그 이미지 저장됨: {debug_crop_path}")
    
    # 최종 크롭
    if size > 0:
        square_image = image[square_y_min:square_y_min+size, square_x_min:square_x_min+size]
        return square_image
    else:
        # 크롭 실패 시 원본 반환
        print("유효한 크롭 영역을 계산할 수 없습니다. 원본 이미지 반환")
        return image

@app.route('/api/post-process-lettering', methods=['POST'])
def post_process_lettering():
    """레터링 이미지 처리 API 엔드포인트 - 여백 제거 및 좌우반전"""
    try:
        # 필수 파라미터 확인
        data = request.json
        if not data:
            return jsonify({"success": False, "error": "요청 데이터가 필요합니다"}), 400
            
        if 'image_path' not in data:
            return jsonify({"success": False, "error": "이미지 경로가 필요합니다"}), 400
            
        # 이미지 경로와 처리 옵션
        image_path = data['image_path']
        full_path = os.path.join('output', image_path)
        
        if not os.path.exists(full_path):
            return jsonify({"success": False, "error": "지정된 이미지를 찾을 수 없습니다"}), 404
        
        # 이미지 로드
        image = cv2.imread(full_path)
        if image is None:
            return jsonify({"success": False, "error": "이미지 로드에 실패했습니다"}), 500
        
        # 후처리 옵션 파싱
        options = data.get('options', {})
        padding = options.get('padding', 5)  # 텍스트 주변 패딩 (기본값: 5픽셀)
        flip = options.get('flip', True)  # 좌우반전 여부 (기본값: True)
        
        # 결과 이미지 경로 생성 (레터링 후처리 형식)
        filename, ext = os.path.splitext(full_path)
        processed_path = f"{filename}_lettering_processed{ext}"
        
        # 레터링 이미지 여백 제거 크롭 및 좌우반전
        processed_image = crop_lettering(image, padding=padding, flip=flip)
        
        # 처리된 이미지 저장
        cv2.imwrite(processed_path, processed_image)
        
        # 파일 생성 시간 기록 (1시간 후 자동 삭제를 위한 시간 속성 설정)
        record_file_creation(processed_path)
        
        # 상대 경로 반환
        relative_path = os.path.relpath(processed_path, 'output')
        
        return jsonify({
            "success": True,
            "original_image": image_path,
            "processed_image": relative_path,
            "process": "lettering_crop_and_flip"
        })
        
    except Exception as e:
        print(f"레터링 처리 오류: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

def crop_lettering(image, padding=10, threshold_value=230, flip=True):
    """
    레터링 텍스트만 정확하게 감지하여 여백을 제거합니다.
    
    Args:
        image: 입력 이미지
        padding: 텍스트 주변에 남길 여백 픽셀 수
        threshold_value: 이진화 임계값 (낮을수록 더 많은 회색 픽셀 감지)
        flip: 좌우반전 여부 (기본값: True)
        
    Returns:
        여백이 제거된 레터링 이미지
    """
    # 디버깅 이미지 저장 경로
    debug_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    # 원본 이미지 저장 (디버깅용)
    cv2.imwrite(os.path.join(debug_dir, 'lettering_original.png'), image)
    
    # 흑백으로 변환
    if len(image.shape) > 2:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image.copy()
    
    # 대비 향상 - 글자를 더 뚜렷하게 만듦
    gray = cv2.convertScaleAbs(gray, alpha=1.5, beta=0)
    
    # 여러 임계값으로 이진화 시도 - 다양한 명암의 텍스트 감지
    threshold_range = [150, 200, 230]
    binary_results = []
    for threshold in threshold_range:
        _, binary = cv2.threshold(gray, threshold, 255, cv2.THRESH_BINARY_INV)
        binary_results.append(binary)
    
    # 모든 이진화 결과 합치기
    combined = binary_results[0]
    for binary in binary_results[1:]:
        combined = cv2.bitwise_or(combined, binary)
    
    # 이진화 결과 저장 (디버깅용)
    cv2.imwrite(os.path.join(debug_dir, 'lettering_binary_combined.png'), combined)
    
    # 노이즈 제거 및 텍스트 보강
    kernel = np.ones((3, 3), np.uint8)
    cleaned = cv2.morphologyEx(combined, cv2.MORPH_OPEN, kernel, iterations=1)
    dilated = cv2.dilate(cleaned, kernel, iterations=1)
    
    # 색상 기반 마스킹 추가 - 검은색 픽셀 감지
    if len(image.shape) > 2:
        # BGR 이미지에서 진한 색상 픽셀 마스크 생성 
        # (R, G, B 모두 낮은 값을 가진 픽셀 = 검은색에 가까운 픽셀)
        dark_mask = cv2.inRange(image, np.array([0, 0, 0]), np.array([60, 60, 60]))
        
        # 이진화 결과와 색상 마스크 합치기
        final_mask = cv2.bitwise_or(dilated, dark_mask)
        cv2.imwrite(os.path.join(debug_dir, 'lettering_color_mask.png'), final_mask)
    else:
        final_mask = dilated
    
    # 외곽선 찾기
    contours, _ = cv2.findContours(final_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    print(f"감지된 윤곽선 수: {len(contours)}")
    
    if not contours:
        print("레터링 텍스트를 감지할 수 없습니다. 원본 이미지 반환")
        return image
    
    # 윤곽선 그리기 (디버깅용)
    contour_image = image.copy()
    cv2.drawContours(contour_image, contours, -1, (0, 255, 0), 2)
    cv2.imwrite(os.path.join(debug_dir, 'lettering_contours.png'), contour_image)
    
    # 모든 콘텐츠를 포함하는 경계 상자 찾기
    x_min, y_min = image.shape[1], image.shape[0]
    x_max, y_max = 0, 0
    
    for cnt in contours:
        # 매우 작은 노이즈도 포함 (면적 제한 2로 낮춤)
        if cv2.contourArea(cnt) > 2:
            x, y, w, h = cv2.boundingRect(cnt)
            x_min = min(x_min, x)
            y_min = min(y_min, y)
            x_max = max(x_max, x + w)
            y_max = max(y_max, y + h)
    
    # 유효한 경계가 없으면
    if x_min >= x_max or y_min >= y_max:
        print("유효한 텍스트 영역을 찾을 수 없습니다. 원본 이미지 반환")
        return image
    
    # 패딩 추가
    x_min = max(0, x_min - padding)
    y_min = max(0, y_min - padding)
    x_max = min(image.shape[1], x_max + padding)
    y_max = min(image.shape[0], y_max + padding)
    
    # 크롭 영역 표시 (디버깅용)
    bbox_image = image.copy()
    cv2.rectangle(bbox_image, (x_min, y_min), (x_max, y_max), (0, 0, 255), 2)
    cv2.imwrite(os.path.join(debug_dir, 'lettering_bbox.png'), bbox_image)
    
    print(f"최종 크롭 영역: ({x_min}, {y_min}) - ({x_max}, {y_max})")
    
    # 최종 크롭
    cropped = image[y_min:y_max, x_min:x_max]
    
    # 좌우반전 적용
    if flip:
        cropped = cv2.flip(cropped, 1)  # 1은 좌우반전을 의미
    
    cv2.imwrite(os.path.join(debug_dir, 'lettering_final_cropped.png'), cropped)
    
    return cropped

@app.route('/api/cleanup', methods=['POST'])
def manual_cleanup():
    """업로드 및 출력 폴더의 파일을 수동으로 정리하는 API 엔드포인트"""
    try:
        # 현재 시간 기준 만료 시간 계산
        now = int(time.time())
        expiry_time = now - (EXPIRE_HOURS * 3600)
        
        # 강제 삭제 여부 (기본값: False)
        force_clean = request.json.get('force_clean', False) if request.json else False
        
        if force_clean:
            # 모든 파일 강제 삭제
            print("모든 파일 강제 삭제 모드")
        else:
            print("1시간 이상 지난 파일만 삭제 모드")
        
        # 정리 작업 수행
        clean_expired_shares()
        
        # 강제 삭제 모드인 경우 추가 정리
        if force_clean:
            # OUTPUT_FOLDER와 UPLOAD_FOLDER의 모든 파일 삭제
            for folder in [OUTPUT_FOLDER, UPLOAD_FOLDER]:
                if os.path.exists(folder):
                    for item in os.listdir(folder):
                        item_path = os.path.join(folder, item)
                        try:
                            if os.path.isfile(item_path):
                                os.remove(item_path)
                                print(f"파일 강제 삭제: {item_path}")
                            elif os.path.isdir(item_path):
                                import shutil
                                shutil.rmtree(item_path)
                                print(f"디렉토리 강제 삭제: {item_path}")
                        except Exception as e:
                            print(f"항목 삭제 중 오류 발생: {e}")
        
        return jsonify({
            "success": True, 
            "message": "파일 정리가 완료되었습니다", 
            "force_clean": force_clean
        })
    except Exception as e:
        print(f"수동 정리 작업 중 오류 발생: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(e)}), 500

# 파일 생성 시간 기록 함수 추가
def record_file_creation(file_path):
    """파일 생성 시간을 기록하여 1시간 후 자동 삭제를 위한 기준을 제공합니다."""
    try:
        # 파일이 존재하는지 확인
        if not os.path.exists(file_path):
            return False
            
        # 파일 속성 설정 (현재 시간으로 수정 시간 업데이트)
        current_time = time.time()
        os.utime(file_path, (current_time, current_time))
        
        # 별도 파일 생성 없이 파일 시간 속성만 업데이트
        # 이제 clean_expired_files 함수에서 이 시간 기준으로 1시간 후 삭제
        return True
    except Exception as e:
        print(f"파일 생성 시간 기록 중 오류 발생: {e}")
        return False

@app.route('/api/latin-info/<uuid>/<animal_type>', methods=['GET'])
def get_latin_info(uuid, animal_type):
    """특정 UUID와 동물 타입에 대한 라틴어 정보를 제공하는 API"""
    try:
        # 디렉토리 경로 생성
        dir_path = os.path.join('output', uuid)
        
        # 가능한 파일명 패턴들
        possible_filenames = [
            f"{uuid}_{animal_type}_latin_info.txt",
            f"{animal_type}_latin_info.txt",
            f"*{animal_type}*latin_info*.txt",
            f"*latin_info*.txt"
        ]
        
        latin_info_path = None
        
        # 패턴 순서대로 파일 찾기
        for filename in possible_filenames:
            matching_files = []
            try:
                import glob
                pattern = os.path.join(dir_path, filename)
                matching_files = glob.glob(pattern)
            except Exception as e:
                print(f"파일 검색 중 오류: {e}")
                continue
                
            if matching_files:
                latin_info_path = matching_files[0]
                print(f"라틴어 정보 파음: {latin_info_path}")
                break
        
        # 디버깅: 디렉터리 내 모든 파일 목록 출력
        try:
            print(f"디렉토리 '{dir_path}' 내 파일 목록:")
            all_files = os.listdir(dir_path)
            for file_name in all_files:
                print(f"  - {file_name}")
        except Exception as e:
            print(f"디렉토리 탐색 중 오류: {e}")
        
        # 라틴어 정보 파일 읽기
        if latin_info_path and os.path.exists(latin_info_path):
            try:
                with open(latin_info_path, 'r', encoding='utf-8') as f:
                    latin_lines = f.readlines()
                    
                    # 첫 번째 줄에서 "라틴어 문구: " 부분을 제거
                    latin_phrase = None
                    if latin_lines and len(latin_lines) > 0:
                        if "라틴어 문구:" in latin_lines[0]:
                            latin_phrase = latin_lines[0].split("라틴어 문구:")[1].strip()
                        else:
                            latin_phrase = latin_lines[0].strip()
                        
                        # 나머지 줄들을 전체 정보로 사용
                        latin_info = "".join(latin_lines[1:]).strip()
                        
                        # 결과 반환
                        return jsonify({
                            "success": True, 
                            "latin_phrase": latin_phrase, 
                            "latin_info": latin_info,
                            "file_path": os.path.relpath(latin_info_path, 'output')
                        })
            except Exception as e:
                print(f"라틴어 정보 파일 읽기 오류: {e}")
        
        # 파일을 찾지 못한 경우 기본값 반환
        return jsonify({
            "success": False,
            "latin_phrase": "error",
            "latin_info": "라틴어 정보를 찾을 수 없습니다",
            "error": "라틴어 정보 파일을 찾을 수 없습니다"
        }), 404
    
    except Exception as e:
        print(f"라틴어 정보 API 오류: {e}")
        return jsonify({
            "success": False,
            "latin_phrase": "error", 
            "latin_info": "오류가 발생했습니다",
            "error": str(e)
        }), 500

@app.route('/api/test-image', methods=['POST'])
def test_image():
    """테스트용 이미지 입력 API"""
    try:
        # 테스트 이미지 경로
        test_image_path = '/home/aitattoo/yungeol/tattoo/set_all/samples/image copy 2.png'
        
        if not os.path.exists(test_image_path):
            return jsonify({"success": False, "error": "테스트 이미지 파일이 존재하지 않습니다"}), 404
            
        # 업로드 폴더에 복사
        filename = f"{uuid.uuid4()}.jpg"
        upload_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        
        import shutil
        shutil.copy(test_image_path, upload_path)
        
        # 성별 정보
        gender = request.json.get('gender', 'male')
        style = request.json.get('style', 'simple')
        
        # 동물 타입 자동 감지
        detected_animal, confidence, detected_features, face_img_path = detect_animal_type(
            upload_path, gender
        )
        
        # 통합 시스템 초기화
        system = MergeSystem()
        
        # 이미지 처리 및 타투 생성
        final_animal_type, facial_features, face_crop_path, tattoo_paths, display_path, lettering_path = system.process_image(
            image_path=upload_path,
            animal_type=detected_animal,
            gender=gender,
            output_file=None,
            prompt_model="gemini-2.5-flash",
            style=style
        )
        
        # 결과 이미지 경로를 상대 경로로 변환
        relative_paths = [os.path.relpath(path, 'output') for path in tattoo_paths]
        relative_display_path = os.path.relpath(display_path, 'output') if display_path else None
        relative_lettering_path = os.path.relpath(lettering_path, 'output') if lettering_path and os.path.exists(lettering_path) else None
        
        return jsonify({
            "success": True,
            "animal_type": final_animal_type,
            "confidence": confidence,
            "tattoo_images": relative_paths,
            "display_image": relative_display_path,
            "lettering_image": relative_lettering_path
        })
        
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True) 
