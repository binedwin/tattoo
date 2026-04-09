import os
from google import genai
from dotenv import load_dotenv

def init_gemini_client():
    """Gemini API 클라이언트를 초기화합니다."""
    # 현재 스크립트 경로 기준으로 .env 파일 로드
    current_dir = os.path.dirname(os.path.abspath(__file__))
    dotenv_path = os.path.join(current_dir, '.env')
    
    # .env 파일 로드
    if os.path.exists(dotenv_path):
        load_dotenv(dotenv_path)
    else:
        print(f"경고: .env 파일을 찾을 수 없습니다: {dotenv_path}")
        load_dotenv()  # 기본 .env 파일 검색 시도
    
    api_key = os.getenv("GEMINI_API_KEY")
    
    if not api_key:
        raise ValueError("GEMINI_API_KEY가 .env 파일에 설정되어 있지 않습니다.")
    
    # Gemini API 클라이언트 초기화
    return genai.Client(api_key=api_key)

def get_output_filename(original_path, suffix, extension=None):
    """원본 파일 경로에서 새로운 출력 파일명 생성"""
    # 원본 파일 이름과 확장자 분리
    _, original_filename = os.path.split(original_path)
    filename_without_ext, original_ext = os.path.splitext(original_filename)
    
    if extension:
        new_filename = f"{filename_without_ext}_{suffix}{extension}"
    else:
        new_filename = f"{filename_without_ext}_{suffix}{original_ext}"
    
    # 현재 스크립트 경로 기준으로 output 디렉토리 생성
    current_dir = os.path.dirname(os.path.abspath(__file__))
    output_base = os.path.join(current_dir, "output")
    
    # 이미지 이름 기반 output 폴더 내 하위 폴더 생성
    image_output_dir = os.path.join(output_base, filename_without_ext)
    os.makedirs(image_output_dir, exist_ok=True)
    
    return os.path.join(image_output_dir, new_filename)