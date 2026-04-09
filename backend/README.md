# AI Tattoo Backend

Flask 기반 API로 얼굴 분석 → 동물상 분류 → Gemini 프롬프트 생성 → 타투·레터링 이미지를 생성합니다. 백엔드는 `/backend` 루트에서 바로 실행되며, 프론트엔드(`frontend/`)와 REST API로 통신합니다.

## 1. 실행 준비
1. **파이썬 가상환경**
   ```bash
   cd /home/aitattoo/Tattoo_Git/backend
   python3 -m venv .venv
   source .venv/bin/activate
   ```
2. **필수 패키지**
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```
3. **환경 변수**
   ```bash
   cp .env.example .env
   # .env에 GEMINI_API_KEY=<your key> 입력
   ```
4. **모델 가중치**: `model/best_man2.pth`, `model/best_woman_2.pth`가 이미 포함되어 있습니다. 다른 경로를 쓰고 싶다면 `inference_unified.py`의 `MODEL_DIR` 상수를 변경하세요.

## 2. 서버 실행
```bash
python app.py
```
- 기본 포트: `5000`
- 주요 엔드포인트: `/health`, `/api/generate-tattoo`, `/api/analyze-animal`, `/api/share/<token>`, `/api/cleanup`
- OpenAPI 스타일 문서는 `docs/server_tattoo_api_interface.md` 참고

## 3. 폴더 구조
```
backend/
├── app.py                # Flask 진입점
├── inference_unified.py  # ResNet34 변형 + 추론 로직
├── merge_system.py       # 얼굴 분석 + 프롬프트 + 이미지 생성 파이프라인
├── tattoo_generator.py   # Gemini 이미지 생성 래퍼
├── tattoo_prompt.py      # 스타일별 프롬프트 빌더
├── face_analyzer.py      # Mediapipe 기반 랜드마크 분석
├── utils.py              # 출력 경로/클라이언트 유틸
├── requirements.txt
├── model/                # best_man2.pth, best_woman_2.pth
├── templates/            # Flask 공유 페이지 템플릿
├── samples/, src/, test_images/
└── cache|output|uploads|shares|logs (런타임 산출물)
```

## 4. 테스트
pytest 기반 테스트를 추가할 경우 아래 명령으로 통합 실행하세요.
```bash
pytest
```

## 5. 배포 노트
- GPU 사용 시 CUDA가 자동 감지됩니다. CPU 모드도 지원됩니다.
- `tattoo_shares.db`는 런타임에 자동 생성됩니다.
- 장기 운영 시 `app.py`의 CORS 허용 도메인과 `/share/<token>` 리디렉션 URL을 환경 변수화하는 것을 권장합니다.
