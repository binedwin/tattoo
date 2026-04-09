import cv2
import numpy as np
import mediapipe as mp
import traceback
from utils import get_output_filename

class FaceAnalyzer:
    """얼굴 분석 및 특징 추출 클래스"""
    
    def __init__(self):
        """얼굴 분석기 초기화"""
        self.mp_face_mesh = mp.solutions.face_mesh
        self.mp_drawing = mp.solutions.drawing_utils
        print("얼굴 분석기가 초기화되었습니다.")
    
    def analyze_face(self, image_path):
        """얼굴 이미지에서 특징 추출"""
        print(f"얼굴 분석 중: {image_path}")
        
        # 이미지 로드
        image = cv2.imread(image_path)
        if image is None:
            raise ValueError(f"이미지를 찾을 수 없습니다: {image_path}")
        
        # BGR에서 RGB로 변환
        image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        
        # 얼굴 메시 추출
        with self.mp_face_mesh.FaceMesh(
            static_image_mode=True,
            max_num_faces=1,
            min_detection_confidence=0.5) as face_mesh:
            
            results = face_mesh.process(image_rgb)
            
            if not results.multi_face_landmarks:
                print("이미지에서 얼굴을 찾을 수 없습니다. 기본 얼굴 특성을 사용합니다.")
                # 얼굴이 감지되지 않을 경우 기본값 사용
                features = {
                    "face_ratio": 1.0,
                    "face_shape": 0.5,  # 타투 생성에 맞게 수치화된 값으로 변환
                    "eye_size": 0.5,
                    "eye_distance": 0.5,
                    "eye_angle": 0.5,
                    "eyebrow_angle": 0.5,
                    "mouth_curve": 0.5,
                    "mouth_height_diff": 0.5,
                    "nose_length": 0.5
                }
                
                # 기본 동물 유형과 특징, 원본 이미지 경로 반환
                return None, features, image_path
            
            # 랜드마크 추출
            landmarks = results.multi_face_landmarks[0].landmark
            
            # 이미지 크기
            h, w, _ = image.shape
            
            # 주요 특징점 계산
            # 1. 얼굴 비율 계산 (가로/세로)
            face_width = self._calculate_distance(landmarks[234], landmarks[454], w, h)
            face_height = self._calculate_distance(landmarks[10], landmarks[152], w, h)
            face_ratio = face_width / face_height if face_height > 0 else 1.0
            
            # 2. 눈 크기 계산
            left_eye_width = self._calculate_distance(landmarks[33], landmarks[133], w, h)
            right_eye_width = self._calculate_distance(landmarks[362], landmarks[263], w, h)
            eye_size = (left_eye_width + right_eye_width) / 2
            
            # 3. 눈 간격 계산
            eye_distance = self._calculate_distance(landmarks[133], landmarks[362], w, h)
            
            # 4. 눈꼬리 각도 계산
            left_eye_inner = (landmarks[133].x * w, landmarks[133].y * h)
            left_eye_outer = (landmarks[33].x * w, landmarks[33].y * h)
            right_eye_inner = (landmarks[362].x * w, landmarks[362].y * h)
            right_eye_outer = (landmarks[263].x * w, landmarks[263].y * h)
            
            left_eye_angle = np.arctan2(left_eye_outer[1] - left_eye_inner[1], left_eye_outer[0] - left_eye_inner[0])
            right_eye_angle = np.arctan2(right_eye_outer[1] - right_eye_inner[1], right_eye_outer[0] - right_eye_inner[0])
            
            # 각도 정규화 (0~1 사이로)
            eye_angle = (np.degrees(left_eye_angle) + np.degrees(right_eye_angle)) / 2
            eye_angle = (eye_angle + 45) / 90  # 눈꼬리가 올라갈수록 1에 가까워짐
            eye_angle = max(0, min(1, eye_angle))  # 0~1 범위로 클리핑
            
            # 5. 눈썹 각도 계산
            left_eyebrow_inner = (landmarks[70].x * w, landmarks[70].y * h)
            left_eyebrow_outer = (landmarks[105].x * w, landmarks[105].y * h)
            right_eyebrow_inner = (landmarks[300].x * w, landmarks[300].y * h)
            right_eyebrow_outer = (landmarks[334].x * w, landmarks[334].y * h)
            
            left_eyebrow_angle = np.arctan2(left_eyebrow_outer[1] - left_eyebrow_inner[1], left_eyebrow_outer[0] - left_eyebrow_inner[0])
            right_eyebrow_angle = np.arctan2(right_eyebrow_outer[1] - right_eyebrow_inner[1], right_eyebrow_outer[0] - right_eyebrow_inner[0])
            
            # 각도 정규화 (0~1 사이로)
            eyebrow_angle = (np.degrees(left_eyebrow_angle) + np.degrees(right_eyebrow_angle)) / 2
            eyebrow_angle = (eyebrow_angle + 45) / 90  # 눈썹이 올라갈수록 1에 가까워짐
            eyebrow_angle = max(0, min(1, eyebrow_angle))  # 0~1 범위로 클리핑
            
            # 6. 입 곡률 계산 (웃는 정도)
            mouth_top = landmarks[13]
            mouth_left = landmarks[61]
            mouth_right = landmarks[291]
            mouth_bottom = landmarks[14]
            
            # 입 중앙 높이 vs 입 끝 높이 차이로 곡률 계산
            mouth_center_y = (mouth_left.y + mouth_right.y) / 2
            mouth_curve = mouth_center_y - mouth_top.y
            
            # 정규화 (0~1 사이로)
            mouth_curve = (mouth_curve + 0.1) / 0.2  # 입이 웃을수록 1에 가까워짐
            mouth_curve = max(0, min(1, mouth_curve))  # 0~1 범위로 클리핑
            
            # 7. 입 높이 차이 계산
            mouth_height = mouth_bottom.y - mouth_top.y
            mouth_height_diff = mouth_height / face_height if face_height > 0 else 0.5
            mouth_height_diff = max(0, min(1, mouth_height_diff * 5))  # 0~1 범위로 정규화 및 클리핑
            
            # 8. 코 길이 계산
            nose_length = self._calculate_distance(landmarks[168], landmarks[2], w, h)
            nose_length_norm = nose_length / face_height if face_height > 0 else 0.5
            nose_length_norm = max(0, min(1, nose_length_norm * 3))  # 0~1 범위로 정규화 및 클리핑
            
            # 9. 얼굴형 판단 (수치 기반)
            face_shape_value = 0.5  # 기본값
            
            # 얼굴 비율에 따른 얼굴형 값 설정 (둥근형:0.2, 계란형:0.4, 각진형:0.6, 다이아몬드형:0.8, 하트형:1.0)
            if face_ratio < 0.8:  # 세로로 긴 얼굴
                face_shape_value = 0.4  # 계란형에 가까움
            elif face_ratio > 1.2:  # 가로로 넓은 얼굴
                face_shape_value = 0.6  # 각진형에 가까움
            elif face_ratio > 1.1:  # 약간 넓은 얼굴
                face_shape_value = 0.8  # 다이아몬드형에 가까움
            else:  # 균형 잡힌 얼굴
                face_shape_value = 0.2  # 둥근형에 가까움
            
            # 특징 요약
            features = {
                "face_ratio": face_ratio,
                "face_shape": face_shape_value,
                "eye_size": eye_size * 10,  # 스케일 조정
                "eye_distance": eye_distance * 5,  # 스케일 조정
                "eye_angle": eye_angle,
                "eyebrow_angle": eyebrow_angle,
                "mouth_curve": mouth_curve,
                "mouth_height_diff": mouth_height_diff,
                "nose_length": nose_length_norm
            }
            
            # 각 특성 값 0~1 사이로 클리핑
            for key in features:
                if key != "face_ratio" and key in features:
                    features[key] = max(0, min(1, features[key]))
            
            print("얼굴 특징:")
            print(f"  얼굴 비율(가로/세로): {face_ratio:.2f}")
            print(f"  얼굴형 값: {face_shape_value:.2f}")
            print(f"  눈 크기: {features['eye_size']:.2f}")
            print(f"  눈 간격: {features['eye_distance']:.2f}")
            print(f"  눈꼬리 각도: {features['eye_angle']:.2f}")
            print(f"  눈썹 각도: {features['eyebrow_angle']:.2f}")
            print(f"  입 곡률: {features['mouth_curve']:.2f}")
            print(f"  입 높이 차이: {features['mouth_height_diff']:.2f}")
            print(f"  코 길이: {features['nose_length']:.2f}")
            
            # 깔끔하게 특징만 반환하도록 수정
            return None, features, image_path  # 동물 유형은 None으로 설정
    
    def _calculate_distance(self, landmark1, landmark2, width=1, height=1):
        """두 랜드마크 사이의 유클리드 거리 계산 (정규화된 좌표)"""
        p1 = (landmark1.x * width, landmark1.y * height)
        p2 = (landmark2.x * width, landmark2.y * height)
        return np.sqrt((p1[0] - p2[0])**2 + (p1[1] - p2[1])**2) / max(width, height)
    
    # FIXME: 미사용 함수 제거
    def map_to_animal(self, features):
        """얼굴 특징을 기반으로 가장 잘 맞는 동물 선택"""
        # 동물 특성 매핑 데이터
        animal_features = {
            "토끼": {
                "round_face": 0.8, "big_eyes": 0.9, "small_nose": 0.8,
                "wide_set_eyes": 0.7, "cute": 0.8, "gentle": 0.7
            },
            "여우": {
                "oval_face": 0.8, "almond_eyes": 0.9, "pointed_features": 0.8,
                "close_set_eyes": 0.7, "clever": 0.8, "elegant": 0.7
            },
            "고양이": {
                "oval_face": 0.7, "almond_eyes": 0.9, "small_nose": 0.7,
                "independent": 0.8, "elegant": 0.7, "mysterious": 0.8
            },
            "판다": {
                "round_face": 0.9, "round_eyes": 0.7, "wide_nose": 0.8,
                "gentle": 0.8, "cute": 0.7, "peaceful": 0.8
            },
            "호랑이": {
                "wide_face": 0.8, "intense_eyes": 0.9, "wide_nose": 0.7,
                "fierce": 0.9, "strong": 0.8, "confident": 0.8
            },
            "강아지": {
                "round_face": 0.7, "round_eyes": 0.8, "medium_nose": 0.7,
                "friendly": 0.9, "playful": 0.8, "loyal": 0.8
            },
            "사슴": {
                "oval_face": 0.7, "big_eyes": 0.9, "small_features": 0.8,
                "gentle": 0.8, "elegant": 0.7, "graceful": 0.8
            },
            "곰": {
                "wide_face": 0.9, "small_eyes": 0.6, "wide_nose": 0.9,
                "strong": 0.8, "gentle": 0.7, "peaceful": 0.7
            },
            "햄스터": {
                "round_face": 0.9, "round_eyes": 0.7, "small_nose": 0.8,
                "cute": 0.8, "playful": 0.7, "energetic": 0.8
            },
            "펭귄": {
                "oval_face": 0.7, "round_eyes": 0.6, "formal": 0.8,
                "dignified": 0.8, "elegant": 0.7, "charming": 0.7
            },
            "올빼미": {
                "round_face": 0.7, "big_eyes": 0.95, "wise": 0.9,
                "calm": 0.8, "mysterious": 0.7, "intelligent": 0.8
            },
            "래서판다": {
                "round_face": 0.7, "big_eyes": 0.8, "small_nose": 0.7,
                "playful": 0.8, "cute": 0.7, "energetic": 0.7
            }
        }
        
        # 영어-한글 동물 매핑
        animal_translation = {
            "rabbit": "토끼",
            "fox": "여우",
            "cat": "고양이",
            "panda": "판다",
            "tiger": "호랑이",
            "dog": "강아지",
            "deer": "사슴",
            "bear": "곰",
            "hamster": "햄스터",
            "penguin": "펭귄",
            "owl": "올빼미",
            "red panda": "래서판다"
        }
        
        # 한글-영어 동물 매핑
        animal_to_english = {v: k for k, v in animal_translation.items()}
        
        scores = {}
        
        # 특성 가중치 조정
        weights = {
            "face_shape": 0.3,      # 얼굴형 중요도 증가
            "eye_features": 0.25,    # 눈 특징 (크기, 간격, 각도)
            "nose_features": 0.15,   # 코 특징
            "mouth_features": 0.15,  # 입 특징
            "personality": 0.15      # 성격적 특징
        }
        
        # 각 동물별 점수 계산
        for animal, traits in animal_features.items():
            score = 0
            
            # 1. 얼굴형 점수
            face_shape_score = 0
            if features["face_shape"] < 0.3:  # 둥근형
                face_shape_score = traits.get("round_face", 0)
            elif features["face_shape"] < 0.5:  # 계란형
                face_shape_score = traits.get("oval_face", 0)
            elif features["face_shape"] < 0.7:  # 각진형
                face_shape_score = traits.get("wide_face", 0)
            else:  # 다이아몬드형 또는 하트형
                face_shape_score = traits.get("pointed_face", 0)
            score += face_shape_score * weights["face_shape"]
            
            # 2. 눈 특징 점수
            eye_score = 0
            # 눈 크기
            if features["eye_size"] > 0.6:
                eye_score += traits.get("big_eyes", 0) * 0.4
            else:
                eye_score += (1 - traits.get("big_eyes", 0)) * 0.4
            # 눈 간격
            if features["eye_distance"] > 0.5:
                eye_score += traits.get("wide_set_eyes", 0) * 0.3
            else:
                eye_score += traits.get("close_set_eyes", 0) * 0.3
            # 눈 각도
            if features["eye_angle"] > 0.5:
                eye_score += traits.get("intense_eyes", 0) * 0.3
            else:
                eye_score += traits.get("gentle_eyes", 0) * 0.3
            score += eye_score * weights["eye_features"]
            
            # 3. 코 특징 점수
            nose_score = 0
            if features["nose_length"] > 0.5:
                nose_score = 1 - traits.get("small_nose", 0)
            else:
                nose_score = traits.get("small_nose", 0)
            score += nose_score * weights["nose_features"]
            
            # 4. 입 특징 점수
            mouth_score = 0
            if features["mouth_curve"] > 0.6:
                mouth_score = (traits.get("playful", 0) + traits.get("friendly", 0)) / 2
            elif features["mouth_curve"] > 0.4:
                mouth_score = (traits.get("friendly", 0) + traits.get("gentle", 0)) / 2
            else:
                mouth_score = (traits.get("calm", 0) + traits.get("wise", 0)) / 2
            score += mouth_score * weights["mouth_features"]
            
            # 5. 성격 점수 (표정과 전체적인 인상)
            personality_score = 0
            if features["eyebrow_angle"] > 0.6:  # 올라간 눈썹
                personality_score += traits.get("playful", 0) * 0.3
            else:  # 일자 또는 내려간 눈썹
                personality_score += traits.get("calm", 0) * 0.3
            
            if features["mouth_height_diff"] > 0.5:  # 입 크기
                personality_score += traits.get("expressive", 0) * 0.3
            else:
                personality_score += traits.get("reserved", 0) * 0.3
            
            # 전반적인 인상
            personality_score += (
                traits.get("cute", 0) * 0.15 +
                traits.get("elegant", 0) * 0.15 +
                traits.get("fierce", 0) * 0.1
            )
            
            score += personality_score * weights["personality"]
            
            # 최종 점수 정규화 (0-1 범위로)
            scores[animal] = min(max(score, 0), 1)
        
        # 최고 점수 동물 선택
        best_animal = max(scores.items(), key=lambda x: x[1])
        
        # 상위 3개 동물 출력
        top_animals = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:3]
        print("\n가장 닮은 동물 TOP 3:")
        for animal, score in top_animals:
            print(f"  {animal} ({animal_to_english.get(animal, animal)}): {score:.2f}")
        
        # 영어 이름으로 반환
        return animal_to_english.get(best_animal[0], best_animal[0]), best_animal[1]