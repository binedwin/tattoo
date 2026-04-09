import os
import base64
import re
import time
import traceback
from io import BytesIO
from PIL import Image
from google.genai import types
from google.genai.errors import ServerError
from utils import init_gemini_client, get_output_filename

class TattooGenerator:
    """타투 이미지 생성 클래스"""
    
    def __init__(self, max_retries=7, retry_delay=1):
        """
        타투 생성기 초기화
        38 45 self.retry_delay 변수 없애고 안으로 모시기 
        Args:
            max_retries (int): API 호출 실패 시 최대 재시도 횟수
            retry_delay (int): 재시도 사이의 대기 시간(초)
        """
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        print("타투 생성기가 초기화되었습니다.")

    def _generate_with_retry(self, client, model_name, contents, config):
        """재시도 로직이 포함된 API 호출"""
        for attempt in range(self.max_retries):
            try:
                return client.models.generate_content_stream(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
            except ServerError as e:
                if attempt < self.max_retries - 1:
                    wait_time = self.retry_delay 
                    print(f"API 호출 실패 (오류 코드: {e.status_code}). {wait_time}초 후 재시도... ({attempt + 1}/{self.max_retries})")
                    time.sleep(wait_time)
                else:
                    raise
            except Exception as e:
                if attempt < self.max_retries - 1:
                    wait_time = self.retry_delay
                    print(f"예상치 못한 에러 발생: {e}. {wait_time}초 후 재시도... ({attempt + 1}/{self.max_retries})")
                    time.sleep(wait_time)
                else:
                    raise

    def generate_tattoo_image(self, prompt: str, gender: str = "male", original_image_path: str = None, save_path: str = None) -> tuple:
        """
        Gemini 2.0 Flash를 사용하여 주어진 프롬프트에 따라 타투 이미지를 생성합니다.
        
        Args:
            prompt (str): 타투 설명 프롬프트
            gender (str): 성별 ('male' 또는 'female')
            original_image_path (str, optional): 원본 이미지 경로
            save_path (str, optional): 저장할 경로
            
        Returns:
            tuple: (생성된 이미지 객체, 저장된 파일 경로)
        """
        client = init_gemini_client()
        
        try:
            # 흑백 라인 아트 제한 추가
            black_white_constraint = "The design must be pure black and white line art only, with absolutely no colors, gradients, or shading. Use solid black lines on white background only. The image must be expressed as black and white line art with clean, precise outlines."
            if not prompt.endswith("."):
                prompt += ". " + black_white_constraint
            else:
                prompt += " " + black_white_constraint
            
            # 성별에 따른 테스트 이미지 경로 설정
            test_image_paths = {
                "male": "test_images/male_example.jpg",
                "female": "test_images/female_example.jpg"
            }
            
            if gender.lower() not in test_image_paths:
                raise ValueError(f"지원되지 않는 성별입니다: {gender}. 'male' 또는 'female'만 사용 가능합니다.")
            
            test_image_path = original_image_path or test_image_paths.get(gender.lower())
            
            # 테스트 이미지 디렉토리 확인 및 생성 (original_image_path가 없을 경우)
            if not original_image_path:
                os.makedirs(os.path.dirname(test_image_path), exist_ok=True)
                
                if not os.path.exists(test_image_path):
                    print(f"테스트 이미지를 찾을 수 없습니다: {test_image_path}")
                    raise FileNotFoundError(f"성별 '{gender}'에 해당하는 테스트 이미지를 찾을 수 없습니다.")
            
            # 파일 업로드
            files = [client.files.upload(file=test_image_path)]
            print(f"테스트 이미지 업로드 완료: {files[0].uri}")
            
            # 콘텐츠 구성
            contents = [
                types.Content(
                    role="user",
                    parts=[
                        types.Part.from_text(text=prompt),
                        types.Part.from_uri(
                            file_uri=files[0].uri,
                            mime_type=files[0].mime_type
                        )
                    ]
                )
            ]
            
            # 생성 설정
            generate_content_config = types.GenerateContentConfig(
                temperature=1.0,
                top_p=0.95,
                top_k=40,
                max_output_tokens=8192,
                response_modalities=["image", "text"],
                response_mime_type="text/plain",
                # 흑백 라인 아트 스타일은 프롬프트로만 제어
            )
            
            print("이미지 생성 요청 중...")
            print(f"사용 프롬프트: {prompt}")
            
            # 이미지 생성 요청 (재시도 로직 적용)
            # model_name = "gemini-2.0-flash-exp-image-generation" # 분당 10까지 커버가능 구모델
            model_name = "gemini-2.5-flash-image" # 분당 1000까지 커버가능 신모델
            print(f"사용 모델: {model_name}")
            
            # 전체 응답 추적
            has_image = False
            full_text_response = ""
            image_data = None
            
            # 스트리밍 응답 처리 (재시도 로직 포함)
            for chunk in self._generate_with_retry(client, model_name, contents, generate_content_config):
                if not chunk.candidates or not chunk.candidates[0].content or not chunk.candidates[0].content.parts:
                    print("빈 청크 수신")
                    continue
                
                print(f"청크 수신: {len(chunk.candidates[0].content.parts)} 파트")
                    
                for part in chunk.candidates[0].content.parts:
                    print(f"파트 타입: {type(part)}")
                    print(f"파트 속성: {dir(part)}")
                    
                    if hasattr(part, 'inline_data') and part.inline_data is not None and hasattr(part.inline_data, 'mime_type') and part.inline_data.mime_type is not None and part.inline_data.mime_type.startswith('image/'):
                        print(f"이미지 데이터 발견: {part.inline_data.mime_type}")
                        print(f"데이터 길이: {len(part.inline_data.data) if part.inline_data.data else 'None'}")
                        
                        has_image = True
                        
                        try:
                            try:
                                if isinstance(part.inline_data.data, str):
                                    image_data = base64.b64decode(part.inline_data.data)
                                else:
                                    image_data = part.inline_data.data
                            except Exception as decode_error:
                                print(f"Base64 디코딩 오류, 데이터를 그대로 사용합니다: {decode_error}")
                                image_data = part.inline_data.data
                            
                            try:
                                image = Image.open(BytesIO(image_data))
                                
                                # 확장자를 .png로 강제 지정
                                if save_path:
                                    base_path = os.path.splitext(save_path)[0]
                                    image_filename = f"{base_path}.png"
                                else:
                                    image_filename = "generated_tattoo.png"
                                
                                os.makedirs(os.path.dirname(image_filename) if os.path.dirname(image_filename) else '.', exist_ok=True)
                                image.save(image_filename, format='PNG')
                                print(f"이미지가 {image_filename}에 저장되었습니다.")
                                
                                return image, image_filename
                            except Exception as img_error:
                                print(f"이미지 처리 중 오류: {img_error}")
                        except Exception as b64_error:
                            print(f"데이터 처리 오류: {b64_error}")
                    
                    elif hasattr(part, 'text') and part.text:
                        print(f"텍스트 응답 받음: {len(part.text)} 글자")
                        full_text_response += part.text
                    else:
                        print("알 수 없는 파트 형식:", part)
            
            if full_text_response:
                print("\n전체 텍스트 응답:")
                print(full_text_response)
            
            if not has_image and full_text_response:
                urls = re.findall(r'https?://\S+', full_text_response)
                if urls:
                    print(f"텍스트 응답에서 URL 발견: {urls}")
                
                data_urls = re.findall(r'data:image/\S+', full_text_response)
                if data_urls:
                    print(f"텍스트 응답에서 이미지 데이터 URL 발견: {data_urls}")
            
            if not has_image:
                simplified_prompt = f"Create a simple tattoo design of a {prompt}"
            
            raise ValueError("생성된 응답에서 이미지를 찾을 수 없습니다.")
        
        except Exception as e:
            print(f"이미지 생성 중 오류 발생: {e}")
            traceback.print_exc()
            return None, None
            