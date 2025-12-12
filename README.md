# AI Tattoo Portfolio Pack

백엔드(Flask)와 프론트엔드(Vite React)를 하나의 깔끔한 구조로 재정비했습니다. `/backend`는 얼굴 분석·타투 생성 API를, `/frontend`는 사용자 경험(UI)과 공유 페이지를 담당합니다.

## 1. 폴더 구조
```
Tattoo_Git/
├── backend/      # Flask + PyTorch + Gemini 파이프라인
├── frontend/     # Vite 기반 UI
├── docs/         # API 명세 등 문서
└── README.md
```

## 2. Backend 빠른 실행
```bash
cd /home/aitattoo/Tattoo_Git/backend
python3 -m venv .venv && source .venv/bin/activate
pip install --upgrade pip && pip install -r requirements.txt
cp .env.example .env  # GEMINI_API_KEY 입력
python app.py
```
- 모델 가중치: `backend/model/best_man2.pth`, `backend/model/best_woman_2.pth`
- 주요 테스트 명령: `pytest`

## 3. Frontend 빠른 실행
```bash
cd /home/aitattoo/Tattoo_Git/frontend
npm install
npm run dev   # 기본 포트 5173
```
- 프로덕션 빌드: `npm run build`
- 테스트: `npm run test`

## 4. 문서 및 운영 팁
- `docs/server_tattoo_api_interface.md`: OpenAPI 스타일 명세 (Introduction → Authentication → Endpoints → Request/Response → Error Codes)
- `backend/logs`, `backend/output`, `backend/uploads` 등은 런타임 산출물이므로 git에 포함되지 않습니다.
- CORS 허용 도메인과 `/share/<token>` 리디렉션 URL은 `app.py` 상단에서 변경 가능합니다.
- GPU가 없으면 PyTorch가 자동으로 CPU 모드로 전환합니다.

## 5. GitHub 업로드 가이드
1. `cd /home/aitattoo/Tattoo_Git`
2. `git init && git remote add origin <your_repo>` (필요 시)
3. `git add . && git commit -m "feat: add ai tattoo portfolio"`
4. `git push -u origin main`

## 6. 다음 활용 아이디어
- 백엔드에 Flask-RESTX를 추가해 Swagger UI를 자동 노출
- 프론트엔드에서 `/api/share/<token>` 응답을 활용한 공유 상세 페이지 고도화
- PyTorch 모델 추론을 TorchScript로 변환해 배포 용량 감소
