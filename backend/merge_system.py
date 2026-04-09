import cv2
import numpy as np
import os
from utils import get_output_filename
from face_analyzer import FaceAnalyzer
from tattoo_prompt import TattooPrompt
from tattoo_generator import TattooGenerator
from inference_unified import FaceDetector, predict_animal
import time
import concurrent.futures

class MergeSystem:
    """얼굴 분석 및 타투 생성 통합 시스템"""
    
    def __init__(self):
        """통합 시스템 초기화"""
        self.face_detector = FaceDetector()
        self.tattoo_prompt = TattooPrompt()
        self.tattoo_generator = TattooGenerator()
        print("얼굴 분석 및 타투 생성 통합 시스템이 초기화되었습니다.")
    
    def _generate_tattoo(self, index, animal_type, gender, facial_features, style, image_path, prompt_model):
        """단일 타투 이미지 생성 함수 (병렬 처리용)"""
        try:
            print(f"\n===== {index}번째 타투 생성 시작 =====")
            
            # 프롬프트 생성
            prompt = self.tattoo_prompt.generate_tattoo_prompt(
                animal_type=animal_type,
                gender=gender,
                facial_features=facial_features,
                style=style,
                model_name=prompt_model
            )
            
            # 타투 이미지 생성
            output_path = get_output_filename(image_path, f"tattoo_{animal_type}_{style}_{index}", ".png")
            result = self.tattoo_generator.generate_tattoo_image(
                prompt=prompt,
                gender=gender,
                original_image_path=image_path,
                save_path=output_path
            )
            
            if result and result[1]:  # 이미지와 경로가 모두 존재하는 경우
                print(f"{index}번째 타투 이미지 생성 성공: {result[1]}")
                return result[1]
            else:
                print(f"{index}번째 타투 이미지 생성 실패")
                return None
        except Exception as e:
            print(f"{index}번째 타투 생성 중 오류 발생: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def process_image(self, image_path: str, animal_type: str = None, gender: str = "male", output_file: str = None, prompt_model: str = "gemini-1.5-flash", style: str = "simple") -> tuple:
        """이미지 처리 및 타투 생성"""
        try:
            print(f"이미지 처리 시작: {image_path}")
            
            # 얼굴 분석
            print(f"얼굴 분석 중: {image_path}")
            face_image, facial_features, _ = self.face_detector.detect_face(image_path)
            
            if face_image is None:
                print("얼굴 분석 실패")
                return None, None, None, [], None, None
            
            # 얼굴 이미지 저장
            base_name = os.path.basename(image_path)
            name, _ = os.path.splitext(base_name)
            temp_dir = os.path.join("output", name, "face_analysis")
            os.makedirs(temp_dir, exist_ok=True)
            face_crop_path = os.path.join(temp_dir, f"{name}_face.jpg")
            cv2.imwrite(face_crop_path, face_image)
            
            # 동물 유형이 지정되지 않은 경우 딥러닝 모델로 예측
            if not animal_type:
                detected_animal, confidence, top3 = predict_animal(face_image, gender)
                print("\n가장 닮은 동물 TOP 3:")
                for animal, conf in top3:
                    print(f"  {animal}: {conf:.2f}")
                animal_type = detected_animal
            
            print(f"최종 선택된 동물 유형: {animal_type}")
            print(f"선택된 스타일: {style}")
            
            # 병렬 처리로 4개의 타투 생성
            tattoo_paths = []
            tasks = []
            
            print("\n===== 타투 생성 병렬 처리 시작 =====")
            # ThreadPoolExecutor를 사용하여 병렬 처리
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
                # 4개의 타투 생성 작업 제출
                futures = [
                    executor.submit(
                        self._generate_tattoo, 
                        i, 
                        animal_type, 
                        gender, 
                        facial_features, 
                        style, 
                        image_path, 
                        prompt_model
                    ) for i in range(1, 5)
                ]
                
                # 결과 수집
                for future in concurrent.futures.as_completed(futures):
                    tattoo_path = future.result()
                    if tattoo_path:
                        tattoo_paths.append(tattoo_path)
            
            print(f"\n총 {len(tattoo_paths)}개의 타투 생성 완료")
            
            # 라틴어 레터링 타투 생성
            print("\n===== 라틴어 레터링 타투 생성 시작 =====")
            lettering_path = None
            latin_phrase = None
            max_retries = 7
            
            for retry in range(max_retries):
                try:
                    # 라틴어 레터링 프롬프트 생성
                    lettering_prompt, latin_phrase, latin_info = self.tattoo_prompt.generate_latin_lettering_prompt(
                        animal_type=animal_type,
                        gender=gender,
                        facial_features=facial_features,
                        model_name=prompt_model
                    )
                    
                    if not lettering_prompt:
                        print(f"라틴어 레터링 프롬프트 생성 실패 (시도 {retry+1}/{max_retries})")
                        if retry < max_retries - 1:
                            print("2초 후 재시도...")
                            time.sleep(2)
                            continue
                        else:
                            break
                    
                    # 레터링 타투 이미지 생성
                    output_path = get_output_filename(image_path, f"{animal_type}_lettering", ".png")
                    result = self.tattoo_generator.generate_tattoo_image(
                        prompt=lettering_prompt,
                        gender=gender,
                        original_image_path=image_path,
                        save_path=output_path
                    )
                    
                    if result and result[1]:
                        lettering_path = result[1]
                        print(f"라틴어 레터링 타투 생성 성공: {lettering_path}")
                        
                        # 라틴어 정보 저장
                        if latin_info:
                            info_path = get_output_filename(image_path, f"{animal_type}_latin_info", ".txt")
                            with open(info_path, 'w', encoding='utf-8') as f:
                                f.write(f"라틴어 문구: {latin_phrase}\n\n")
                                f.write(latin_info)
                        
                        break
                    else:
                        print(f"라틴어 레터링 타투 생성 실패 (시도 {retry+1}/{max_retries})")
                        if retry < max_retries - 1:
                            print("2초 후 재시도...")
                            time.sleep(2)
                        else:
                            print("최대 재시도 횟수 초과")
                
                except Exception as e:
                    print(f"라틴어 레터링 타투 생성 중 오류 발생: {e}")
                    import traceback
                    traceback.print_exc()
                    
                    if retry < max_retries - 1:
                        print(f"2초 후 재시도... (시도 {retry+1}/{max_retries})")
                        time.sleep(2)
                    else:
                        print("최대 재시도 횟수 초과")
            
            # 최종 결과 디스플레이 생성
            if tattoo_paths:
                display_path = self.create_final_display(
                    original_image_path=image_path,
                    face_crop_path=face_crop_path,
                    tattoo_paths=tattoo_paths,
                    animal_type=animal_type,
                    lettering_path=lettering_path
                )
                print(f"최종 결과 디스플레이가 '{display_path}'에 저장되었습니다.")
                return animal_type, facial_features, face_crop_path, tattoo_paths, display_path, lettering_path
            else:
                print("타투 생성에 실패했습니다.")
                return None, None, None, [], None, None
            
        except Exception as e:
            print(f"이미지 처리 중 오류 발생: {e}")
            import traceback
            traceback.print_exc()
            return None, None, None, [], None, None
    
    def create_final_display(self, original_image_path, face_crop_path, tattoo_paths, animal_type, lettering_path=None):
        """최종 결과 디스플레이 이미지 생성 (2x2 그리드 + 레터링)"""
        # tattoo_paths가 리스트가 아니면 리스트로 변환 (기존 호환성 유지)
        if not isinstance(tattoo_paths, list):
            tattoo_paths = [tattoo_paths]
        
        if not original_image_path or not tattoo_paths:
            print("결과 디스플레이를 생성할 수 없습니다: 필요한 이미지가 부족합니다.")
            return None
        
        try:
            # 원본 이미지 로드
            original_img = cv2.imread(original_image_path)
            if original_img is None:
                print("결과 디스플레이를 생성할 수 없습니다: 원본 이미지 로드 실패")
                return None
            
            # 타투 이미지 로드
            tattoo_images = []
            for path in tattoo_paths:
                img = cv2.imread(path)
                if img is not None:
                    tattoo_images.append(img)
                else:
                    print(f"이미지 로드 실패: {path}")
            
            if not tattoo_images:
                print("결과 디스플레이를 생성할 수 없습니다: 타투 이미지 로드 실패")
                return None
            
            # 레터링 이미지 로드
            lettering_img = None
            if lettering_path and os.path.exists(lettering_path):
                lettering_img = cv2.imread(lettering_path)
                if lettering_img is None:
                    print(f"레터링 이미지 로드 실패: {lettering_path}")
            
            # 이미지 크기 설정 (2x2 그리드)
            grid_size = 300  # 각 셀의 크기
            padding = 30     # 패딩
            
            # 결과 이미지 높이 계산 (레터링 이미지가 있으면 추가 행 포함)
            rows = 2
            if lettering_img is not None:
                rows = 3  # 레터링을 위한 추가 행
            
            # 결과 이미지 생성 (그리드 + 패딩)
            result_width = grid_size * 2 + padding * 3
            result_height = grid_size * rows + padding * (rows + 1)
            result_img = np.ones((result_height, result_width, 3), dtype=np.uint8) * 255  # 흰색 배경
            
            # 원본 이미지를 왼쪽 상단 코너에 배치
            original_height, original_width = original_img.shape[:2]
            original_aspect = original_width / original_height
            
            if original_aspect > 1:  # 가로가 더 김
                new_width = grid_size
                new_height = int(grid_size / original_aspect)
            else:  # 세로가 더 김
                new_height = grid_size
                new_width = int(grid_size * original_aspect)
                
            original_img_resized = cv2.resize(original_img, (new_width, new_height))
            
            # 원본 이미지를 왼쪽 상단 코너에 배치
            x_offset = padding + (grid_size - new_width) // 2
            y_offset = padding + (grid_size - new_height) // 2
            result_img[y_offset:y_offset+new_height, x_offset:x_offset+new_width] = original_img_resized
            
            # 타투 이미지를 나머지 3칸에 배치
            positions = [
                (1, 0),  # 오른쪽 상단
                (0, 1),  # 왼쪽 하단
                (1, 1)   # 오른쪽 하단
            ]
            
            # 사용 가능한 타투 이미지 수와 그리드 위치 수 중 더 작은 값 사용
            num_tattoos = min(len(tattoo_images), len(positions))
            
            # 타투 이미지가 3개 미만이면, 첫 번째 이미지를 반복해서 남은 칸 채우기
            while len(tattoo_images) < len(positions):
                tattoo_images.append(tattoo_images[0] if tattoo_images else None)
            
            for idx, (col, row) in enumerate(positions):
                if idx >= len(tattoo_images) or tattoo_images[idx] is None:
                    continue
                    
                # 타투 이미지 크기 조정
                tattoo_img = tattoo_images[idx]
                tattoo_height, tattoo_width = tattoo_img.shape[:2]
                tattoo_aspect = tattoo_width / tattoo_height
                
                if tattoo_aspect > 1:  # 가로가 더 김
                    new_width = grid_size
                    new_height = int(grid_size / tattoo_aspect)
                else:  # 세로가 더 김
                    new_height = grid_size
                    new_width = int(grid_size * tattoo_aspect)
                    
                tattoo_img_resized = cv2.resize(tattoo_img, (new_width, new_height))
                
                # 이미지 배치
                x = col * grid_size + (col + 1) * padding + (grid_size - new_width) // 2
                y = row * grid_size + (row + 1) * padding + (grid_size - new_height) // 2
                
                result_img[y:y+new_height, x:x+new_width] = tattoo_img_resized
            
            # 레터링 이미지 배치 (하단 중앙)
            if lettering_img is not None:
                lettering_height, lettering_width = lettering_img.shape[:2]
                lettering_aspect = lettering_width / lettering_height
                
                # 레터링 이미지 크기 조정 (가로 길이를 기준으로 두 셀 너비에 맞춤)
                new_width = grid_size * 2
                new_height = int(new_width / lettering_aspect)
                
                # 높이가 한 셀 높이를 초과하면 높이를 기준으로 조정
                if new_height > grid_size:
                    new_height = grid_size
                    new_width = int(new_height * lettering_aspect)
                
                lettering_img_resized = cv2.resize(lettering_img, (new_width, new_height))
                
                # 이미지 배치 (하단 중앙)
                x = (result_width - new_width) // 2
                y = 2 * grid_size + 2 * padding + (grid_size - new_height) // 2
                
                result_img[y:y+new_height, x:x+new_width] = lettering_img_resized
            
            # 결과 저장
            display_output_path = get_output_filename(original_image_path, "final_display_grid", ".png")
            cv2.imwrite(display_output_path, result_img)
            
            print(f"최종 결과 디스플레이가 '{display_output_path}'에 저장되었습니다.")
            return display_output_path
        
        except Exception as e:
            print(f"결과 디스플레이 생성 중 오류 발생: {e}")
            import traceback
            traceback.print_exc()
            return None