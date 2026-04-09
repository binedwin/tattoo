import torch
import torch.nn as nn
from torchvision import transforms, models
from PIL import Image
import torch.nn.functional as F
import os
import cv2
import numpy as np
import mediapipe as mp
import argparse
import json
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MODEL_DIR = BASE_DIR / "model"

# --------------------------------------------------------------------------------
# 1) 모델 아키텍처 정의
# --------------------------------------------------------------------------------
class EnhancedResNet(nn.Module):
    def __init__(self, num_classes):
        super(EnhancedResNet, self).__init__()
        # ResNet34 기반
        self.model = models.resnet34(pretrained=False)
        
        # 첫 번째 컨볼루션 레이어 수정
        self.model.conv1 = nn.Conv2d(1, 64, kernel_size=3, stride=1, padding=1, bias=False)
        self.model.maxpool = nn.Identity()
        
        # 추가 컨볼루션 레이어
        self.extra_conv = nn.Sequential(
            nn.Conv2d(64, 64, kernel_size=3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.Conv2d(64, 64, kernel_size=3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True)
        )
        
        # 개선된 Attention 메커니즘
        self.attention = nn.Sequential(
            nn.Conv2d(512, 256, kernel_size=1),
            nn.ReLU(inplace=True),
            nn.Conv2d(256, 1, kernel_size=1),
            nn.Sigmoid()
        )
        
        # FPN (Feature Pyramid Network)
        self.fpn = nn.ModuleList([
            nn.Conv2d(512, 256, kernel_size=1),
            nn.Conv2d(256, 256, kernel_size=1),
            nn.Conv2d(128, 256, kernel_size=1)
        ])
        
        # 개선된 FC 레이어
        self.model.fc = nn.Sequential(
            nn.Linear(512 + 256 * 3, 512),
            nn.ReLU(),
            nn.Dropout(0.5),
            nn.Linear(512, 256),
            nn.ReLU(),
            nn.Dropout(0.3),
            nn.Linear(256, num_classes)
        )
    
    def forward(self, x):
        # ResNet34의 초기 레이어들
        x = self.model.conv1(x)
        x = self.model.bn1(x)
        x = self.model.relu(x)
        
        # 추가 컨볼루션 레이어
        x = self.extra_conv(x)
        
        # ResNet34의 레이어들
        x1 = self.model.layer1(x)
        x2 = self.model.layer2(x1)
        x3 = self.model.layer3(x2)
        x4 = self.model.layer4(x3)
        
        # Attention 적용
        attention_weights = self.attention(x4)
        x4 = x4 * attention_weights
        
        # FPN 적용
        fpn_features = []
        fpn_features.append(self.fpn[0](x4))
        fpn_features.append(self.fpn[1](x3))
        fpn_features.append(self.fpn[2](x2))
        
        # Global Average Pooling
        x4 = self.model.avgpool(x4)
        x4 = torch.flatten(x4, 1)
        
        # FPN features 처리
        fpn_features = [F.adaptive_avg_pool2d(f, (1, 1)) for f in fpn_features]
        fpn_features = [torch.flatten(f, 1) for f in fpn_features]
        
        # 모든 특징 결합
        combined_features = torch.cat([x4] + fpn_features, dim=1)
        
        # 최종 분류
        x = self.model.fc(combined_features)
        return x

# --------------------------------------------------------------------------------
# 2) 얼굴 감지 및 추출 클래스
# --------------------------------------------------------------------------------
class FaceDetector:
    def __init__(self):
        self.mp_face_detection = mp.solutions.face_detection
        self.mp_face_mesh = mp.solutions.face_mesh
        self.mp_drawing = mp.solutions.drawing_utils
    
    def detect_face(self, image_path, output_dir=None, save_results=True):
        """이미지에서 얼굴을 감지하고 추출합니다."""
        print(f"이미지에서 얼굴 감지 중: {image_path}")
        
        # 이미지 로드
        image = cv2.imread(image_path)
        if image is None:
            print(f"이미지를 로드할 수 없습니다: {image_path}")
            return None, None, None
        
        # RGB로 변환
        image_rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        h, w, _ = image.shape
        
        # 얼굴 감지
        with self.mp_face_detection.FaceDetection(
            model_selection=1, min_detection_confidence=0.5
        ) as face_detection:
            results = face_detection.process(image_rgb)
            
            if not results.detections:
                print("이미지에서 얼굴을 찾을 수 없습니다.")
                return None, None, None
            
            # 가장 큰 얼굴 선택
            largest_face = None
            largest_area = 0
            
            for detection in results.detections:
                bbox = detection.location_data.relative_bounding_box
                x, y, w_box, h_box = int(bbox.xmin * w), int(bbox.ymin * h), \
                                     int(bbox.width * w), int(bbox.height * h)
                
                # 음수 좌표 처리
                x = max(0, x)
                y = max(0, y)
                
                # 경계 넘어가는 부분 처리
                w_box = min(w_box, w - x)
                h_box = min(h_box, h - y)
                
                area = w_box * h_box
                if area > largest_area:
                    largest_area = area
                    largest_face = (x, y, w_box, h_box)
            
            if largest_face is None:
                print("유효한 얼굴 영역을 찾을 수 없습니다.")
                return None, None, None
                
            x, y, w_box, h_box = largest_face
            
            # 얼굴 영역 확장 (20%)
            padding_x = int(w_box * 0.2)
            padding_y = int(h_box * 0.2)
            
            x1 = max(0, x - padding_x)
            y1 = max(0, y - padding_y)
            x2 = min(w, x + w_box + padding_x)
            y2 = min(h, y + h_box + padding_y)
            
            # 얼굴 영역 추출
            face_image = image[y1:y2, x1:x2]
            
            # 얼굴 특징 분석
            face_features = self.analyze_facial_features(image_rgb)
            
            # 결과 저장
            if save_results and output_dir:
                os.makedirs(output_dir, exist_ok=True)
                
                # 원본 이미지에 얼굴 영역 표시
                annotated_image = image.copy()
                cv2.rectangle(annotated_image, (x1, y1), (x2, y2), (0, 255, 0), 2)
                
                # 파일명 생성
                base_name = os.path.basename(image_path)
                name, ext = os.path.splitext(base_name)
                
                # 결과 저장
                cv2.imwrite(os.path.join(output_dir, f"{name}_detected{ext}"), annotated_image)
                cv2.imwrite(os.path.join(output_dir, f"{name}_face{ext}"), face_image)
                
                # 얼굴 특징 저장
                if face_features:
                    with open(os.path.join(output_dir, f"{name}_features.json"), 'w') as f:
                        json.dump(face_features, f, indent=2)
            
            return face_image, face_features, largest_face
    
    def analyze_facial_features(self, image_rgb):
        """얼굴 특징을 분석합니다."""
        with self.mp_face_mesh.FaceMesh(
            static_image_mode=True,
            max_num_faces=1,
            refine_landmarks=True,
            min_detection_confidence=0.5
        ) as face_mesh:
            
            results = face_mesh.process(image_rgb)
            
            if not results.multi_face_landmarks:
                print("얼굴 랜드마크를 찾을 수 없습니다.")
                return None
            
            landmarks = results.multi_face_landmarks[0].landmark
            h, w, _ = image_rgb.shape
            
            # 주요 특징 계산
            # 얼굴 비율 계산 (가로/세로)
            face_width = self._calculate_distance(landmarks[234], landmarks[454], w, h)
            face_height = self._calculate_distance(landmarks[10], landmarks[152], w, h)
            face_ratio = face_width / face_height if face_height > 0 else 0
            
            # 눈 크기 계산
            left_eye_width = self._calculate_distance(landmarks[33], landmarks[133], w, h)
            right_eye_width = self._calculate_distance(landmarks[362], landmarks[263], w, h)
            eye_size = (left_eye_width + right_eye_width) / 2
            
            # 눈 간격 계산
            eye_distance = self._calculate_distance(landmarks[133], landmarks[362], w, h)
            
            # 입 곡률 계산
            mouth_top = landmarks[13]
            mouth_left = landmarks[61]
            mouth_right = landmarks[291]
            mouth_bottom = landmarks[14]
            mouth_center_y = (mouth_left.y + mouth_right.y) / 2
            mouth_curve = mouth_center_y - mouth_top.y
            
            # 코 길이 계산
            nose_length = self._calculate_distance(landmarks[168], landmarks[2], w, h)
            
            # 얼굴형 숫자값으로 표현
            face_shape_value = 0.5  # 기본값 (둥근형)
            if face_ratio < 0.85:
                face_shape_value = 0.2  # 긴 얼굴
            elif face_ratio < 0.95:
                face_shape_value = 0.4  # 타원형 얼굴
            elif face_ratio > 1.05:
                face_shape_value = 0.8  # 넓은 얼굴
            
            # 정규화
            eye_size_norm = min(max(eye_size * 10, 0), 1)
            eye_distance_norm = min(max(eye_distance * 3, 0), 1)
            mouth_curve_norm = min(max((mouth_curve + 0.05) * 5, 0), 1)
            nose_length_norm = min(max(nose_length * 5, 0), 1)
            
            return {
                "face_ratio": min(max(face_ratio * 0.5, 0), 1),
                "face_shape": face_shape_value,
                "eye_size": eye_size_norm,
                "eye_distance": eye_distance_norm,
                "mouth_curve": mouth_curve_norm,
                "nose_length": nose_length_norm,
                "raw_face_ratio": face_ratio
            }
    
    def _calculate_distance(self, landmark1, landmark2, width=1, height=1):
        """두 랜드마크 사이의 유클리드 거리 계산"""
        p1 = (landmark1.x * width, landmark1.y * height)
        p2 = (landmark2.x * width, landmark2.y * height)
        return np.sqrt((p1[0] - p2[0])**2 + (p1[1] - p2[1])**2) / max(width, height)


# --------------------------------------------------------------------------------
# 4) 모델 로드 및 추론 함수
# --------------------------------------------------------------------------------
def setup_inference_man():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"남성용 모델 로드 중... 장치: {device}")
    
    # 모델 설정
    num_classes = 9  # bear, cat, dinosaur, dog, horse, monkey, mouse, snake, tiger
    model = EnhancedResNet(num_classes)
    
    # 가중치 로드
    try:
        checkpoint = torch.load(str(MODEL_DIR / "best_man2.pth"), map_location=device)
        model.load_state_dict(checkpoint['model_state_dict'])
        print("남성용 모델 가중치 로드 완료")
    except Exception as e:
        print(f"남성용 모델 로드 오류: {e}")
    
    model = model.to(device)
    model.eval()
    
    # 클래스 이름 설정
    class_names = ['bear', 'cat', 'dinosaur', 'dog', 'horse', 'monkey', 'mouse', 'snake', 'tiger']
    
    # 이미지 전처리
    transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.Grayscale(num_output_channels=1),
        transforms.ToTensor(),
        transforms.Normalize(
            mean=[0.485],
            std=[0.229]
        )
    ])
    
    return model, transform, class_names, device

def setup_inference_woman():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"여성용 모델 로드 중... 장치: {device}")
    
    # 모델 설정
    num_classes = 6  # cat, dog, fox, deer, rabbit, snake
    model = EnhancedResNet(num_classes)
    
    # 가중치 로드
    try:
        checkpoint = torch.load(str(MODEL_DIR / "best_woman_2.pth"), map_location=device)
        model.load_state_dict(checkpoint['model_state_dict'])
        print("여성용 모델 가중치 로드 완료")
    except Exception as e:
        print(f"여성용 모델 로드 오류: {e}")
    
    model = model.to(device)
    model.eval()
    
    # 클래스 이름 설정 - 모델 학습 시 사용한 순서대로 수정
    # 원래 순서: ['cat', 'deer', 'dog', 'fox', 'rabbit', 'snake']
    # 수정된 순서: 실제 모델이 학습된 순서
    class_names = ['rabbit', 'cat', 'deer', 'dog', 'fox', 'snake']
    
    # 이미지 전처리
    transform = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.Grayscale(num_output_channels=1),
        transforms.ToTensor(),
        transforms.Normalize(
            mean=[0.485],
            std=[0.229]
        )
    ])
    
    return model, transform, class_names, device

def predict_animal(face_image, gender="auto", face_features=None):
    """성별에 따라 적절한 모델로 동물상을 예측합니다."""
    if face_image is None:
        print("얼굴 이미지가 없습니다.")
        return None, 0.0, None
    
    # PIL 이미지로 변환
    if isinstance(face_image, np.ndarray):
        face_image_pil = Image.fromarray(cv2.cvtColor(face_image, cv2.COLOR_BGR2RGB))
    else:
        face_image_pil = face_image
    

    # 성별에 따른 모델 로드
    if gender.lower() == "female":
        model, transform, class_names, device = setup_inference_woman()
        
        # 사슴(deer) 클래스 인덱스 찾기
        deer_index = class_names.index('deer') if 'deer' in class_names else -1
    else:  # 기본값은 male
        model, transform, class_names, device = setup_inference_man()
        # 마우스(mouse) 클래스 인덱스 찾기 - 과적합 방지를 위한 코드 추가
        mouse_index = class_names.index('mouse') if 'mouse' in class_names else -1
    
    # 이미지 전처리
    image_tensor = transform(face_image_pil).unsqueeze(0).to(device)
    
    # 추론
    with torch.no_grad():
        outputs = model(image_tensor)
        # 디버깅: 원시 출력값 확인
        print("\n원시 모델 출력값:")
        for i, val in enumerate(outputs[0]):
            print(f"클래스 {i} ({class_names[i] if i < len(class_names) else '알 수 없음'}): {val.item():.4f}")
        
        # 여성 모델에서 사슴 클래스 편향 보정 (deer 클래스가 항상 높게 나오는 문제 해결)
        if gender.lower() == "female" and deer_index >= 0:
            # 사슴 클래스에 페널티 적용 (출력값 조정)
            deer_penalty = 0.8  # 조정 계수
            outputs[0, deer_index] *= deer_penalty
            print(f"\n사슴 클래스(인덱스 {deer_index}) 조정 후 출력값: {outputs[0, deer_index].item():.4f}")
        # 남성 모델에서 mouse 클래스 편향 보정 (과적합 방지)
        elif gender.lower() != "female" and mouse_index >= 0:
            # mouse 클래스에 페널티 적용 (출력값 조정)
            mouse_penalty = 0.8  # 조정 계수
            outputs[0, mouse_index] *= mouse_penalty
            print(f"\n마우스 클래스(인덱스 {mouse_index}) 조정 후 출력값: {outputs[0, mouse_index].item():.4f}")
        
        probabilities = F.softmax(outputs, dim=1)
        confidence, predicted = torch.max(probabilities, 1)
        
        # 디버깅: softmax 후 확률값 확인
        print("\nSoftmax 후 확률:")
        for i, val in enumerate(probabilities[0]):
            print(f"클래스 {i} ({class_names[i] if i < len(class_names) else '알 수 없음'}): {val.item():.4%}")
        
        # 상위 3개 클래스와 확률 추출
        top3_prob, top3_indices = torch.topk(probabilities, min(3, len(class_names)))
        
        # 결과 출력
        print("\n동물상 예측 결과:")
        top3_results = []
        for i in range(len(top3_indices[0])):
            animal = class_names[top3_indices[0][i]]
            prob = top3_prob[0][i].item()
            print(f"{animal}: {prob:.2%}")
            top3_results.append((animal, prob))
        
        predicted_class = predicted.item()
        predicted_animal = class_names[predicted_class]
        print(f"\n최종 예측: 클래스 {predicted_class} ({predicted_animal}), 확률: {confidence.item():.4f}")
        
        return predicted_animal, confidence.item(), top3_results

# --------------------------------------------------------------------------------
# 5) 이미지 및 디렉토리 처리 함수
# --------------------------------------------------------------------------------
def process_single_image(image_path, output_dir=None, gender="auto"):
    """단일 이미지 처리"""
    print(f"\n이미지 처리 시작: {image_path}")
    
    if not os.path.exists(image_path):
        print(f"이미지 파일을 찾을 수 없습니다: {image_path}")
        return None
    
    # 출력 디렉토리 설정
    if not output_dir:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = f"results_{timestamp}"
    
    os.makedirs(output_dir, exist_ok=True)
    
    # 얼굴 감지
    face_detector = FaceDetector()
    face_image, face_features, face_box = face_detector.detect_face(
        image_path, output_dir, save_results=True
    )
    
    if face_image is None:
        print("얼굴 감지 실패")
        return None
    
    # 동물상 예측
    animal, confidence, top3 = predict_animal(face_image, gender, face_features)
    
    # 결과 이미지 생성
    result_image = create_result_image(image_path, face_box, animal, confidence, top3, output_dir)
    
    # 결과 저장
    result = {
        "image_path": image_path,
        "animal": animal,
        "confidence": confidence,
        "top3": top3,
        "gender": gender,
        "face_features": face_features,
        "result_image_path": result_image
    }
    
    # JSON 저장
    base_name = os.path.basename(image_path)
    name, _ = os.path.splitext(base_name)
    result_json_path = os.path.join(output_dir, f"{name}_result.json")
    
    with open(result_json_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    
    print(f"결과 저장 완료: {result_json_path}")
    print(f"동물상 결과: {animal} ({confidence:.2%})")
    
    return result

def process_directory(dir_path, output_dir=None, gender="auto"):
    """디렉토리 내 모든 이미지 처리"""
    print(f"\n디렉토리 처리 시작: {dir_path}")
    
    if not os.path.exists(dir_path):
        print(f"디렉토리를 찾을 수 없습니다: {dir_path}")
        return None
    
    # 출력 디렉토리 설정
    if not output_dir:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = f"results_{timestamp}"
    
    os.makedirs(output_dir, exist_ok=True)
    
    # 이미지 확장자
    image_extensions = ['.jpg', '.jpeg', '.png', '.bmp']
    
    # 결과 저장
    results = []
    
    # 디렉토리 내 이미지 파일 처리
    for filename in os.listdir(dir_path):
        file_ext = os.path.splitext(filename)[1].lower()
        if file_ext in image_extensions:
            image_path = os.path.join(dir_path, filename)
            
            try:
                # 이미지 처리
                result = process_single_image(
                    image_path, 
                    output_dir=os.path.join(output_dir, os.path.splitext(filename)[0]),
                    gender=gender
                )
                
                if result:
                    results.append(result)
                
            except Exception as e:
                print(f"이미지 '{filename}' 처리 중 오류 발생: {e}")
                import traceback
                traceback.print_exc()
    
    # 결과 요약 저장
    summary_path = os.path.join(output_dir, "results_summary.json")
    with open(summary_path, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    
    print(f"\n처리 완료: 총 {len(results)}개 이미지")
    print(f"결과 요약: {summary_path}")
    
    return results

def create_result_image(image_path, face_box, animal, confidence, top3, output_dir):
    """결과 시각화 이미지 생성"""
    # 원본 이미지 로드
    image = cv2.imread(image_path)
    
    # 얼굴 영역이 있으면 표시
    if face_box:
        x, y, w, h = face_box
        cv2.rectangle(image, (x, y), (x + w, y + h), (0, 255, 0), 2)
    
    # 결과 텍스트 추가
    font = cv2.FONT_HERSHEY_SIMPLEX
    cv2.putText(image, f"동물상: {animal}", (10, 30), font, 1, (0, 0, 255), 2)
    cv2.putText(image, f"확률: {confidence:.2%}", (10, 70), font, 1, (0, 0, 255), 2)
    
    # 상위 3개 결과 추가
    y_pos = 110
    for i, (animal_name, prob) in enumerate(top3):
        cv2.putText(image, f"{i+1}. {animal_name}: {prob:.2%}", (10, y_pos), font, 0.7, (0, 0, 255), 2)
        y_pos += 30
    
    # 결과 저장
    base_name = os.path.basename(image_path)
    name, ext = os.path.splitext(base_name)
    result_path = os.path.join(output_dir, f"{name}_result{ext}")
    cv2.imwrite(result_path, image)
    
    return result_path

# --------------------------------------------------------------------------------
# 6) 메인 실행 코드
# --------------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description='얼굴 이미지에서 동물상 분석')
    parser.add_argument('--image', type=str, help='분석할 이미지 경로')
    parser.add_argument('--dir', type=str, help='분석할 이미지 디렉토리 경로')
    parser.add_argument('--gender', type=str, default='male', 
                        choices=['male', 'female'],
                        help='성별 (male: 남성, female: 여성)')
    parser.add_argument('--output', type=str, default=None, help='결과 저장 디렉토리')
    
    args = parser.parse_args()
    
    # 단일 이미지 처리
    if args.image:
        if os.path.exists(args.image):
            process_single_image(args.image, args.output, args.gender)
        else:
            print(f"이미지 파일을 찾을 수 없습니다: {args.image}")
    
    # 디렉토리 처리
    elif args.dir:
        if os.path.exists(args.dir):
            process_directory(args.dir, args.output, args.gender)
        else:
            print(f"디렉토리를 찾을 수 없습니다: {args.dir}")
    
    else:
        print("--image 또는 --dir 옵션을 지정해주세요.")
        parser.print_help()

if __name__ == "__main__":
    main() 