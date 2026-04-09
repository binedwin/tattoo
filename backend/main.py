import argparse
import os
from merge_system import MergeSystem
from utils import get_output_filename
from inference_unified import(
    EnhancedResNet, 
    FaceDetector,
    setup_inference_man,
    setup_inference_woman,
    predict_animal
)

def detect_animal_type(image_path, gender):
    # 얼굴 감지
    face_detector = FaceDetector()
    face_image, face_features, _ = face_detector.detect_face(
        image_path, temp_dir, save_results=True
    )
    
    # 동물상 예측
    animal_type, confidence, top3 = predict_animal(face_image, gender)

def main():
    """얼굴 분석 기반 타투 생성 시스템의 메인 함수"""
    parser = argparse.ArgumentParser(description='얼굴 분석 기반 타투 생성 시스템')
    
    parser.add_argument('--image', type=str, required=True,
                        help='입력 얼굴 이미지 경로')
    
    parser.add_argument('--animal', type=str, default=None,
                        help='타투에 표현할 동물 유형 (기본값: 얼굴 분석 기반 추천)')
    
    parser.add_argument('--gender', type=str, choices=['male', 'female'], required=True,
                        help='대상의 성별 (필수 입력: male 또는 female)')
    
    parser.add_argument('--output', type=str, default=None,
                        help='생성된 타투 이미지를 저장할 경로');
    
    parser.add_argument('--prompt-model', type=str, default="gemini-1.5-flash",
                        choices=["gemini-1.5-flash", "gemini-1.5-pro", "gemini-1.0-pro"],
                        help='프롬프트 생성에 사용할 Gemini 모델 (기본값: gemini-1.5-flash)')
    
    parser.add_argument('--auto-detect', action='store_true',
                        help='자동으로 동물 타입을 감지할지 여부')
    
    args = parser.parse_args()
    
    try:
        # 통합 시스템 초기화
        system = MergeSystem()
        
        # 이미지 처리 및 타투 생성
        animal_type, facial_features, face_crop_path, tattoo_paths, display_path, lettering_path = system.process_image(
            image_path=args.image,
            animal_type=args.animal,
            gender=args.gender,
            output_file=args.output,
            prompt_model=args.prompt_model
        )
        
        if (animal_type is None or args.auto_detect) and args.image:
            print("자동 동물 타입 감지를 실행합니다...")
            detected_animal, confidence, detected_features, face_img_path = detect_animal_type(
                args.image, args.gender
            )
        
        # 최종 결과 디스플레이 생성
        if tattoo_paths:
            # 결과 정보를 텍스트 파일로 저장
            result_info = f"""처리 완료!
- 원본 이미지: {args.image}
- 선택된 동물: {animal_type}
- 생성된 타투 개수: {len(tattoo_paths)}개
"""
            # 개별 타투 정보 추가
            for i, path in enumerate(tattoo_paths, 1):
                result_info += f"- 타투 #{i}: {path}\n"
            
            # 레터링 타투 정보 추가
            if lettering_path and os.path.exists(lettering_path):
                result_info += f"- 레터링 타투: {lettering_path}\n"
                
                # 라틴어 정보 파일 경로
                latin_info_path = get_output_filename(args.image, f"{animal_type}_latin_info", ".txt")
                if os.path.exists(latin_info_path):
                    with open(latin_info_path, 'r', encoding='utf-8') as f:
                        latin_info = f.read()
                        result_info += f"\n라틴어 정보:\n{latin_info}\n"
            
            if display_path:
                result_info += f"""- 최종 결과 그리드: {display_path}

모든 결과물은 output/{os.path.splitext(os.path.basename(args.image))[0]} 폴더에 저장되었습니다."""
                
                # 결과 정보 파일 경로 생성
                result_info_path = get_output_filename(args.image, "info", ".txt")
                
                # 결과 정보 저장
                with open(result_info_path, 'w', encoding='utf-8') as f:
                    f.write(result_info)
                
                print("\n처리 완료!")
                print(f"- 원본 이미지: {args.image}")
                print(f"- 선택된 동물: {animal_type}")
                print(f"- 생성된 타투 개수: {len(tattoo_paths)}개")
                
                # 개별 타투 정보 출력
                for i, path in enumerate(tattoo_paths, 1):
                    print(f"  * 타투 #{i}: {path}")
                
                # 레터링 타투 정보 출력
                if lettering_path and os.path.exists(lettering_path):
                    print(f"- 레터링 타투: {lettering_path}")
                    
                    # 라틴어 정보 파일 경로
                    latin_info_path = get_output_filename(args.image, f"{animal_type}_latin_info", ".txt")
                    if os.path.exists(latin_info_path):
                        with open(latin_info_path, 'r', encoding='utf-8') as f:
                            latin_info = f.readlines()
                            if len(latin_info) > 0:
                                print(f"- 라틴어 문구: {latin_info[0].strip()}")
                
                print(f"- 최종 결과 그리드: {display_path}")
                print(f"\n모든 결과물은 output/{os.path.splitext(os.path.basename(args.image))[0]} 폴더에 저장되었습니다.")
            else:
                print("\n처리 완료되었지만 최종 결과 디스플레이 생성에 실패했습니다.")
        else:
            print("\n얼굴 분석에는 성공했지만 타투 생성에 실패했습니다.")
    
    except Exception as e:
        print(f"오류 발생: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()