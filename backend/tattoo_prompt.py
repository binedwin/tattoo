import traceback
from utils import init_gemini_client
import re

class TattooPrompt:
    """타투 프롬프트 생성 클래스"""
    
    def __init__(self):
        """타투 프롬프트 생성기 초기화"""
        print("타투 프롬프트 생성기가 초기화되었습니다.")
    
    def parse_facial_features(self, facial_data):
        """얼굴 특징 데이터를 텍스트 형태로 변환합니다."""
        features_text = []
        
        # 얼굴 비율(가로/세로) 해석
        if 'face_ratio' in facial_data:
            value = facial_data['face_ratio']
            if value > 1.2:
                features_text.append("세로가 긴 형태")
            elif value < 0.8:
                features_text.append("가로가 긴 형태")
            else:
                features_text.append("균형잡힌 비율")
        
        # 눈 크기 계산
        if 'eye_size' in facial_data:
            value = facial_data['eye_size']
            if value > 0.6:
                features_text.append("큰 눈 형태")
            elif value < 0.4:
                features_text.append("작은 눈 형태")
            else:
                features_text.append("중간 눈 크기")
        
        # 눈 간격 계산
        if 'eye_distance' in facial_data:
            value = facial_data['eye_distance']
            if value > 0.6:
                features_text.append("넓은 눈 간격")
            elif value < 0.4:
                features_text.append("좁은 눈 간격")
            else:
                features_text.append("자연스러운 눈 간격")
        
        # 눈꼬리 각도 계산
        if 'eye_angle' in facial_data:
            value = facial_data['eye_angle']
            if value > 0.7:
                features_text.append("올라간 눈꼬리")
            elif value < 0.3:
                features_text.append("내려간 눈꼬리")
            else:
                features_text.append("수평의 눈꼬리")
        
        # 눈썹 각도 계산
        if 'eyebrow_angle' in facial_data:
            value = facial_data['eyebrow_angle']
            if value > 0.7:
                features_text.append("매우 올라간 눈썹")
            elif value > 0.6:
                features_text.append("올라간 눈썹")
            elif value < 0.3:
                features_text.append("내려간 눈썹")
            else:
                features_text.append("자연스러운 눈썹")
        
        # 입 곡률 계산
        if 'mouth_curve' in facial_data:
            value = facial_data['mouth_curve']
            if value > 0.6:
                features_text.append("상승된 입 곡선")
            elif value < 0.4:
                features_text.append("하강된 입 곡선")
            else:
                features_text.append("자연스러운 입 곡선")
        
        # 입 높이 차이 계산
        if 'mouth_height_diff' in facial_data:
            value = facial_data['mouth_height_diff']
            if value > 0.6:
                features_text.append("입 끝이 올라간 형태")
            elif value < 0.4:
                features_text.append("입 끝이 내려간 형태")
            else:
                features_text.append("평행한 입 형태")
        
        # 코 길이 계산
        if 'nose_length' in facial_data:
            value = facial_data['nose_length']
            if value > 0.6:
                features_text.append("긴 코 형태")
            elif value < 0.4:
                features_text.append("짧은 코 형태")
            else:
                features_text.append("중간 코 길이")
        
        # 얼굴형 판단
        if 'face_shape' in facial_data:
            value = facial_data['face_shape']
            shapes = {
                0.2: "둥근형",
                0.4: "계란형",
                0.6: "각진형",
                0.8: "다이아몬드형",
                1.0: "하트형"
            }
            # 가장 가까운 얼굴형 찾기
            closest_shape = min(shapes.keys(), key=lambda x: abs(x - value))
            features_text.append(f"{shapes[closest_shape]} 얼굴")
        
        return features_text
    
    def generate_tattoo_prompt(self, animal_type, gender, facial_features, style="simple", model_name="gemini-2.5-flash"):
        """
        Gemini API를 사용하여 개인화된 타투 프롬프트를 생성합니다.
        
        Args:
            animal_type (str): 생성할 동물 타입
            gender (str): 성별 ('male' 또는 'female')
            facial_features (dict): 얼굴 특징 데이터
            style (str): 타투 스타일 ('cute', 'pretty', 'simple', 'chic')
            model_name (str): 사용할 Gemini 모델 이름
            
        Returns:
            str: 생성된 타투 프롬프트
        """
        client = init_gemini_client()
        
        # 성별 검증
        if gender.lower() not in ["male", "female"]:
            raise ValueError(f"지원되지 않는 성별입니다: {gender}. 'male' 또는 'female'만 사용 가능합니다.")
            
        # 스타일 검증
        valid_styles = ["cute", "pretty", "simple", "chic"]
        if style.lower() not in valid_styles:
            print(f"지원되지 않는 스타일입니다: {style}. 기본값 'simple'을 사용합니다.")
            style = "simple"
        
        # 얼굴 특징 분석 텍스트로 변환
        features_text = self.parse_facial_features(facial_features)
        features_str = ", ".join(features_text)
        
        # 동물별 특성 매핑 추가
        animal_characteristics = {
            "cat": "우아함, 독립성, 신비로움",
            "tiger": "힘, 위엄, 용기",
            "fox": "영리함, 적응력, 교묘함",
            "bear": "강인함, 보호, 지구력",
            "deer": "우아함, 부드러움, 온화함",
            "snake": "변화, 지혜, 치유",
            "rabbit": "행운, 풍요, 민첩함",
            "horse": "자유, 힘, 고결함",
            "dog": "충성심, 우정, 보호"
        }
        
        # 동물 특성 가져오기 (없으면 기본값 사용)
        animal_char = animal_characteristics.get(animal_type.lower(), "독특함, 힘, 아름다움")
        
        # 스타일별 프롬프트 템플릿 정의
        if style.lower() == "cute":
            prompt_request = f"""
            당신은 귀여운 타투 디자인 프롬프트 전문가입니다. 아래 정보를 바탕으로 매우 귀여운 이미지 생성 AI 프롬프트를 작성해 주세요.

            ## 입력 정보
            - 동물 유형: {animal_type}
            - 동물 특성: {animal_char}
            - 얼굴 특징: {features_str}
            - 성별: {gender}
            
            ## 이미지 스타일 요구사항
            - 스타일: 귀엽고 깜찍한 카툰 스타일의 흑백 라인 아트 타투 디자인
            - 디테일: 단순화된 형태와 과장된 귀여운 특징 (큰 눈, 작은 입, 귀여운 표정)
            - 배경: 순수한 흰색 배경 (RGB 255,255,255)
            - 구성: 단일 도안으로 구성된 타투 디자인
            - 선 타입: 부드럽고 귀여운 곡선의 라인
            - 색상: 순수한 흑백만 사용, 컬러 없음
            - 캔버스 크기: 정사각형 형태로 고정 (1:1 비율)
            
            ## 필수 포함 요소
            - 사용자의 얼굴 특징({features_str})을 동물 디자인에 반영하여 개인화된 특성 부여
            - 동물의 귀여운 버전 (키치(Kitsch)한 스타일)
            - 귀여운 눈과 표정으로 친근한 이미지 표현
            - 단순화된 형태의 귀여운 윤곽선
            - 작은 디테일로 사랑스러운 느낌 강조
            - 경쾌하고 즐거운 느낌의 디자인
            - 순수한 흑백 라인 아트로만 표현
            
            ## 절대 포함하면 안 되는 요소
            - 무서운 표정이나 공격적인 특징
            - 복잡한 세부 묘사나 사실적인 표현
            - 어두운 느낌의 요소
            - 배경이나 추가 장식 요소
            - 텍스트나 글자
            - 컬러 또는 색상 요소
            - 그라데이션이나 음영
            - 실사화된 사진이나 이미지
            - 사람의 팔, 손, 피부 등 인체 부위
            - 피부나 신체 표면과 유사한 배경
            - 사람에게 적용된 타투 모형 이미지
            - 3D 렌더링 효과나 그림자
            - 순수한 타투 디자인 외 다른 요소
            - 실제적인 질감이나 재질
            
            아래 형식의 프롬프트를 다음 규칙에 따라 작성해 주세요:
            1. 영어로만 작성할 것
            2. 하나의 연속된 문단으로 작성할 것
            3. 귀엽고 친근한 분위기를 강조할 것
            4. 모델이 이해할 수 있는 명확한 시각적 설명을 포함할 것
            5. 흑백 라인 아트만을 강조할 것
            6. 프롬프트만 반환할 것 (추가 설명이나 다른 텍스트 불필요)
            
            이 프롬프트는 gemini-2.0-flash-exp-image-generation 모델에서 사용될 예정입니다.
            """
        
        elif style.lower() == "pretty":
            prompt_request = f"""
            당신은 아름다운 타투 디자인 프롬프트 전문가입니다. 아래 정보를 바탕으로 매우 아름답고 우아한 이미지 생성 AI 프롬프트를 작성해 주세요.
    
            ## 입력 정보
            - 동물 유형: {animal_type}
            - 동물 특성: {animal_char}
            - 얼굴 특징: {features_str}
            - 성별: {gender}
            
            ## 이미지 스타일 요구사항
            - 스타일: 아름답고 우아한 흑백 라인 아트 타투 디자인
            - 디테일: 섬세한 라인과 부드러운 곡선, 우아한 흐름, 나비, 꽃 등의 아름다움을 상징하는 요소가 포함될 수 있다.
            - 배경: 순수한 흰색 배경 (RGB 255,255,255)
            - 구성: 단일 도안으로 구성된 타투 디자인
            - 장식: 미니멀한 꽃, 식물, 흑백 패턴 요소
            - 색상: 순수한 흑백만 사용, 컬러 없음
            - 캔버스 크기: 정사각형 형태로 고정 (1:1 비율)
            
            ## 절대적 필수 포함 요소
            - 사용자의 얼굴 특징({features_str})을 동물 디자인에 반영하여 개인화된 특성 부여(매우중요)
            - 동물의 아름다운 측면을 강조한 우아한 디자인
            - 부드러운 흐름과 유기적인 곡선으로 표현
            - 섬세한 디테일로 우아함 강조
            - 여성스럽고 세련된 느낌의 장식적 요소
            - 흑백 라인 아트로만 표현
            
            ## 절대 포함하면 안 되는 요소
            - 어둡거나 공격적인 표현
            - 투박하거나 각진 선
            - 복잡하고 지저분한 디자인
            - 너무 강한 대비
            - 텍스트나 글자
            - 컬러 또는 색상 요소
            - 그라데이션이나 복잡한 음영
            - 실사화된 사진이나 이미지
            - 사람의 팔, 손, 피부 등 인체 부위
            - 피부나 신체 표면과 유사한 배경
            - 사람에게 적용된 타투 모형 이미지
            - 3D 렌더링 효과나 그림자
            - 순수한 타투 디자인 외 다른 요소
            - 실제적인 질감이나 재질
            
            아래 형식의 프롬프트를 다음 규칙에 따라 작성해 주세요:
            1. 영어로만 작성할 것
            2. 하나의 연속된 문단으로 작성할 것 
            3. 아름답고 우아한 느낌을 강조할 것
            4. 모델이 이해할 수 있는 명확한 시각적 설명을 포함할 것
            5. 흑백 라인 아트만을 강조할 것
            6. 프롬프트만 반환할 것 (추가 설명이나 다른 텍스트 불필요)
            
            이 프롬프트는 gemini-2.0-flash-exp-image-generation 모델에서 사용될 예정입니다.
            """
        
        elif style.lower() == "chic":
            prompt_request = f"""
            당신은 시크한 타투 디자인 프롬프트 전문가입니다. 아래 정보를 바탕으로 세련되고 모던한 이미지 생성 AI 프롬프트를 작성해 주세요.

            ## 입력 정보
            - 동물 유형: {animal_type}
            - 동물 특성: {animal_char}
            - 얼굴 특징: {features_str}
            - 성별: {gender}
            
            ## 이미지 스타일 요구사항
            - 스타일: 시크하고 칼, 뱀, 장미등이 포함된 날카롭고 카리스마 있는 흑백 라인 아트 타투 디자인
            - 디테일: 날카로운 직선, 명확한 형태, 칼, 장미, 뱀, 달, 다이아몬드 등의 요소가 포함될 수 있는 흑백 라인 아트 타투 디자인
            - 배경: 순수한 흰색 배경 (RGB 255,255,255)
            - 구성: 단일 도안으로 구성된 타투 디자인
            - 디자인: 귀엽지 않고, 디테일한 요소가 결합한 세련된 형태
            - 색상: 순수한 흑백만 사용, 컬러 없음
            - 캔버스 크기: 정사각형 형태로 고정 (1:1 비율)
            
            ## 절대적 필수 포함 요소
            - 사용자의 얼굴 특징({features_str})을 동물 디자인에 반영하여 개인화된 특성 부여 (매우중요)
            - 동물의 특징을 포함하고 카리스마있는 형태로 표현
            - 날카로운 각도와 직선이 포함된 세련된 라인
            - 흑백 대비가 강한 디자인
            - 공간의 효율적 활용과 비대칭적 요소
            - 모던하고 도시적인 느낌의 섹시하고 세련된 이미지
            - 흑백 라인 아트로만 표현
            
            ## 절대 포함하면 안 되는 요소
            - 복잡하고 지저분한 디테일
            - 귀엽거나 만화적인 표현
            - 전통적인 타투 요소
            - 텍스트나 글자
            - 컬러 또는 색상 요소
            - 그라데이션이나 복잡한 음영
            - 실사화된 사진이나 이미지
            - 사람의 팔, 손, 피부 등 인체 부위
            - 피부나 신체 표면과 유사한 배경
            - 사람에게 적용된 타투 모형 이미지
            - 3D 렌더링 효과나 그림자
            - 순수한 타투 디자인 외 다른 요소
            - 실제적인 질감이나 재질
            
            아래 형식의 프롬프트를 다음 규칙에 따라 작성해 주세요:
            1. 영어로만 작성할 것
            2. 하나의 연속된 문단으로 작성할 것 
            3. 시크하고 모던한 느낌을 강조할 것
            4. 모델이 이해할 수 있는 명확한 시각적 설명을 포함할 것
            5. 흑백 라인 아트만을 강조할 것
            6. 프롬프트만 반환할 것 (추가 설명이나 다른 텍스트 불필요)
            
            이 프롬프트는 gemini-2.0-flash-exp-image-generation 모델에서 사용될 예정입니다.
            """
            
        else:  # simple 스타일(기본값)
            prompt_request = f"""
            당신은 수채화 타투 디자인 프롬프트 전문가입니다. 아래 정보를 바탕으로 담백하고 디테일이 살아있는 수채화 스타일의 흑백 타투 디자인 AI 프롬프트를 작성해 주세요.

            ## 입력 정보
            - 동물 유형: {animal_type}
            - 동물 특성: {animal_char}
            - 얼굴 특징: {features_str}
            - 성별: {gender}
            
            ## 이미지 스타일 요구사항
            - 스타일: 수채화 기법의 흑백 타투 디자인
            - 디테일: 담백하고 과장 없지만 디테일이 살아있는 수채화 표현
            - 명암: 흑백 톤으로 강조된 수채화 효과와 자연스러운 명암
            - 배경: 순수한 흰색 배경 (RGB 255,255,255)
            - 구성: 단일 도안으로 구성된 타투 디자인
            - 색상: 순수한 흑백만 사용, 컬러 없음
            - 캔버스 크기: 정사각형 형태로 고정 (1:1 비율)
            
            ## 절대적 필수 포함 요소
            - 사용자의 얼굴 특징({features_str})을 동물 디자인에 섬세하게 반영하여 개인화된 요소 추가 (매우중요)
            - 동물의 본질적인 특징을 수채화 기법으로 표현
            - 자연스러운 번짐과 수채화 효과로 생동감 부여
            - 흑백 톤의 명암 대비를 통한 깊이감 표현
            - 과장 없이 자연스럽고 담백한 느낌의 디자인
            - 수채화 특유의 투명한 느낌과 섬세한 디테일 조화
            - 흑백 수채화 스타일로만 표현
            - 성의없으면 안됨 
            
            ## 절대 포함하면 안 되는 요소
            - 과도하게 복잡한 패턴이나 장식
            - 지나치게 강한 선이나 두꺼운 윤곽선
            - 과도한 장식 요소
            - 텍스트나 글자
            - 컬러 또는 색상 요소 (흑백 톤만 사용)
            - 실사화된 사진이나 이미지
            - 사람의 팔, 손, 피부 등 인체 부위
            - 피부나 신체 표면과 유사한 배경
            - 사람에게 적용된 타투 모형 이미지
            - 3D 렌더링 효과
            - 순수한 타투 디자인 외 다른 요소
            - 너무 진하거나 무거운 표현
            
            아래 형식의 프롬프트를 다음 규칙에 따라 작성해 주세요:
            1. 영어로만 작성할 것
            2. 하나의 연속된 문단으로 작성할 것 
            3. 수채화 느낌의 담백하고 섬세한 흑백 디자인을 강조할 것
            4. 모델이 이해할 수 있는 명확한 시각적 설명을 포함할 것
            5. 흑백 수채화 스타일만을 강조할 것
            6. 프롬프트만 반환할 것 (추가 설명이나 다른 텍스트 불필요)
        
            
            이 프롬프트는 gemini-2.0-flash-exp-image-generation 모델에서 사용될 예정입니다.
            """
        
        print(f"Gemini API에 프롬프트 생성 요청 중... (사용 모델: {model_name}, 스타일: {style})")
        
        try:
            response = client.models.generate_content(model=model_name, contents=prompt_request)
            generated_prompt = response.text.strip()
            
            print("\n======= 생성된 타투 프롬프트 =======")
            print(generated_prompt)
            print("===================================\n")
            
            return generated_prompt
        
        except Exception as e:
            print(f"프롬프트 생성 중 오류 발생: {e}")
            traceback.print_exc()
            return None
            
    def generate_latin_lettering_prompt(self, animal_type, gender, facial_features, model_name="gemini-2.5-flash"):
        """
        Gemini API를 사용하여 동물을 묘사하는 라틴어 문구 프롬프트를 생성합니다.
        """
        client = init_gemini_client()
        
        # 성별 검증
        if gender.lower() not in ["male", "female"]:
            raise ValueError(f"지원되지 않는 성별입니다: {gender}. 'male' 또는 'female'만 사용 가능합니다.")
        
        # 얼굴 특징 분석 텍스트로 변환
        features_text = self.parse_facial_features(facial_features)
        features_str = ", ".join(features_text)
        
        # Gemini에게 라틴어 문구 프롬프트 생성 요청
        prompt_request = f"""
        동물 유형 "{animal_type}"의 특성과 성격을 잘 묘사하는 짧은 라틴어 문구를 2단어 ~ 5단어사이로 생성해주세요.
        이 문구는 "{features_str}"와 같은 얼굴 특징과 "{gender}" 성별을 가진 사람에게 어울리는 타투 문구가 될 것입니다.
        
        라틴어 문구는 다음 조건을 만족해야 합니다:
        1. 최소 2개, 최대 5개의 단어로 구성
        2. 동물의 핵심 특성이나 성격을 표현할 것
        3. 아름답고 강렬한 의미를 담을 것
        4. 철학적이거나 영감을 주는 내용일 것
        
        라틴어 문구만 첫 번째 줄에 명확하게 적어주시고, 그 다음에 설명을 해주세요.
        
        예시 응답 형식:
        Fortis Ursus
        - 영어 번역: Strong Bear
        - 한국어 번역: 강인한 곰
        - 의미 설명: 곰의 강함과 힘을 상징합니다.
        """
        
        print(f"Gemini API에 라틴어 레터링 프롬프트 생성 요청 중... (사용 모델: {model_name})")
        
        try:
            response = client.models.generate_content(model=model_name, contents=prompt_request)
            generated_response = response.text.strip()
            
            print("\n======= 생성된 라틴어 레터링 프롬프트 =======")
            print(generated_response)
            print("===========================================\n")
            
            # 응답에서 라틴어 문구 추출 (개선된 로직)
            lines = generated_response.split('\n')
            latin_phrase = None
            
            # 1. 첫 번째 줄이 라틴어 문구일 가능성이 높음
            if lines and lines[0].strip():
                first_line = lines[0].strip()
                # 특수 문자 제거 (*, -, ** 등)
                cleaned_line = re.sub(r'^\s*[-*]+\s*|\s*[-*]+\s*$', '', first_line)
                # 볼드체 마크다운 제거 (**text**)
                cleaned_line = re.sub(r'\*\*(.*?)\*\*', r'\1', cleaned_line)
                
                # 라틴어 문구는 일반적으로 2개의 단어로 구성
                if len(cleaned_line.split()) >= 1 and len(cleaned_line.split()) <= 3:
                    latin_phrase = cleaned_line
            
            # 2. 백업: 라인별로 검색
            if not latin_phrase:
                for line in lines:
                    line = line.strip()
                    # 특수 문자 제거
                    cleaned_line = re.sub(r'^\s*[-*]+\s*|\s*[-*]+\s*$', '', line)
                    # 볼드체 마크다운 제거
                    cleaned_line = re.sub(r'\*\*(.*?)\*\*', r'\1', cleaned_line)
                    
                    # "라틴어" 또는 "Latin" 키워드가 포함된 줄 검색
                    if "라틴어" in line or "Latin" in line.lower():
                        # 콜론 뒤의 내용 추출
                        if ":" in line:
                            latin_phrase = line.split(":", 1)[1].strip()
                            break
                    # 2단어 구성의 라인 찾기
                    elif len(cleaned_line.split()) >= 1 and len(cleaned_line.split()) <= 3 and not ":" in cleaned_line:
                        # 번역이나 설명 줄 제외
                        if not any(keyword in cleaned_line.lower() for keyword in ["번역", "의미", "설명", "translation", "meaning"]):
                            latin_phrase = cleaned_line
                            break
            
            # 3. 만약 여전히 찾지 못했다면, 첫 2-3단어 사용
            if not latin_phrase and lines:
                for line in lines:
                    cleaned_line = re.sub(r'^\s*[-*]+\s*|\s*[-*]+\s*$', '', line.strip())
                    cleaned_line = re.sub(r'\*\*(.*?)\*\*', r'\1', cleaned_line)
                    words = cleaned_line.split()
                    if len(words) >= 1 and len(words) <= 3:
                        latin_phrase = cleaned_line
                        break
            
            # 최종 확인: "Fortis Ursus"와 같은 형식인가?
            if latin_phrase:
                words = latin_phrase.split()
                if len(words) >= 1 and len(words) <= 3:
                    print(f"추출된 라틴어 문구: {latin_phrase}")
                    
                    # 성별에 따른 레터링 스타일 분기
                    if gender.lower() == "female":
                        # 여성용 - 우아한 캘리그라피 스타일
                        lettering_prompt = f"""
                        Create an artistic calligraphic tattoo design featuring the Latin phrase "{latin_phrase}" with elegant typography.
                        
                        Style requirements:
                        - Use a flowing, artistic calligraphy style with graceful curves and flourishes
                        - Create a balanced composition with harmonious letterforms
                        - Include subtle decorative elements that enhance the letters (like delicate swashes or gentle line variations)
                        - Maintain elegant letter connections and flowing transitions between characters
                        - Use varying line weights to create dynamic visual rhythm (thinner upstrokes, thicker downstrokes)
                        - Create a design with sophisticated letterforms that appear hand-crafted
                        - Add artistic flourishes that extend from initial or final letters for elegance
                        - Structure the text in a visually interesting layout (slight arc, gentle wave, or artistic arrangement)
                        - Pure white background (RGB 255,255,255)
                        - Black ink only with refined line variations
                        - Be formatted as a horizontal rectangle with balanced proportions
                        
                        The text should be the central focus with an elegant, timeless appearance
                        suitable for a {gender} with {animal_type}-like qualities. The design must use only black ink
                        with sophisticated typography that appears hand-crafted rather than mechanical.
                        
                        IMPORTANT - DO NOT INCLUDE:
                        - Any photorealistic elements or images
                        - Human body parts like arms, hands, or skin
                        - Any backgrounds resembling skin or body surfaces
                        - Tattoo mockups showing the design on a person
                        - 3D rendering effects or shadows
                        - Any elements other than the pure tattoo design itself
                        - Color elements of any kind
                        - Overly complex or illegible letterforms
                        
                        Create ONLY a refined calligraphic tattoo design that balances artistry with readability.
                        """
                    else:
                        # 남성용 - 대담하고 강렬한 타이포그래피 스타일
                        lettering_prompt = f"""
                        Create a sophisticated and authentic typographic tattoo design featuring the Latin phrase "{latin_phrase}" with profound visual impact.
                        
                        Style requirements:
                        - Use a refined blend of classical serif typography with subtle contemporary elements
                        - Create deliberate contrast between thick and thin strokes with precision craftsmanship
                        - Design letterforms with depth, gravitas and timeless character
                        - Implement balanced negative space and sophisticated composition that honors the textual meaning
                        - Structure the typography with architectural precision and classical proportions
                        - Maintain perfect letter spacing that enhances readability and dignity
                        - Create a composition that gives the Latin phrase an air of wisdom and permanence
                        - Incorporate subtle details inspired by ancient manuscript lettering or stone carving techniques
                        - Use pure black against pristine white background (RGB 255,255,255)
                        - Ensure letterforms appear meticulously hand-crafted with authentic character
                        - Design with restrained elegance that communicates genuine meaning rather than decorative excess
                        - Format as a balanced rectangular composition with classical proportions
                        
                        The design should convey profound meaning through sophisticated craftsmanship,
                        suitable for a {gender} with {animal_type}-like qualities. The typography should have
                        a sense of permanence, authority, and timeless wisdom.
                        
                        IMPORTANT - DO NOT INCLUDE:
                        - Any photorealistic elements or images
                        - Human body parts like arms, hands, or skin
                        - Any backgrounds resembling skin or body surfaces
                        - Tattoo mockups showing the design on a person
                        - 3D rendering effects or shadows
                        - Any elements other than the pure tattoo design itself
                        - Color elements of any kind
                        - Trendy or novelty typographic treatments that might appear dated
                        - Decorative elements that distract from the textual meaning
                        - Illegible or overly stylized text that sacrifices readability
                        
                        Create ONLY a sophisticated typographic tattoo design that conveys authentic meaning and lasting significance.
                        """
                    
                    print("\n======= 최종 레터링 타투 프롬프트 =======")
                    print(lettering_prompt)
                    print("=======================================\n")
                    
                    return lettering_prompt, latin_phrase, generated_response
            
            print("라틴어 문구를 추출할 수 없습니다.")
            return None, None, generated_response
        
        except Exception as e:
            print(f"라틴어 레터링 프롬프트 생성 중 오류 발생: {e}")
            traceback.print_exc()
            return None, None, None