# 서버(ai_tattoo)_api_interface

## Introduction
AI Tattoo 서버는 얼굴 업로드 → Mediapipe 분석 → ResNet34 기반 동물상 분류 → Gemini 이미지 생성을 하나의 Flask API로 제공합니다. 결과물(타투, 디스플레이, QR 공유 페이지)은 `output/`, `shares/` 디렉터리에 저장됩니다.

## Authentication
- 외부 토큰이 없는 공개 REST API입니다.
- 서버 내부에서는 `.env`에 저장된 `GEMINI_API_KEY`로 Google Generative AI SDK(genai.Client)를 초기화합니다.

## Endpoints
| Method | Path | 설명 |
|--------|------|------|
| GET | `/health` | 서버 상태 확인 |
| POST | `/api/generate-tattoo` | 이미지 업로드 후 타투·레터링 생성 |
| POST | `/api/analyze-animal` | 얼굴 이미지를 분석하고 TOP 동물상 반환 |
| POST | `/api/post-process-tattoo` | 생성된 타투 이미지를 1:1 비율로 보정 |
| POST | `/api/post-process-lettering` | 레터링 여백 제거 및 좌우 반전 |
| POST | `/api/create-share` | 기존 결과물을 토큰으로 묶어 QR 코드 생성 |
| GET | `/api/share/<token>` | 토큰 기반 결과물 JSON 응답 |
| GET | `/share/<token>` | 결과를 HTML 템플릿으로 렌더링 |
| GET | `/api/images/<path>` | `output/` 또는 `shares/`의 산출물 직접 전송 |
| GET | `/api/latin-info/<uuid>/<animal>` | 특정 UUID의 라틴어 설명 조회 |
| POST | `/api/cleanup` | 만료된 업로드·산출물 삭제 |
| POST | `/api/test-image` | 샘플 이미지를 통한 통합 테스트 |

## Request and Response
### 1) `/api/generate-tattoo`
- Content-Type: `multipart/form-data`
- 필수 필드: `image`(jpg/png), `gender`(`male`|`female`)
- 선택 필드: `style`(`simple|cute|pretty|chic`), `prompt_model`
- Response 200
```json
{
  "success": true,
  "animal_type": "cat",
  "confidence": 0.87,
  "tattoo_images": ["6d8c.../tattoo_cat_simple_1.png"],
  "display_image": "6d8c.../final_display_grid.png",
  "lettering_image": "6d8c.../cat_lettering.png",
  "latin_phrase": "AMOR VINCIT OMNIA",
  "latin_info": "사랑은 모든 것을 이긴다",
  "share_url": "https://<frontend>/share/AB12CD34",
  "qr_code": "AB12CD34_qr.png",
  "expires_at": "2025-11-27 12:30:00"
}
```
- Response 400/500: `{ "success": false, "error": "message" }`

### 2) `/api/analyze-animal`
- Content-Type: `multipart/form-data`
- Response 200
```json
{
  "success": true,
  "animal_type": "lion",
  "confidence": 0.73,
  "face_image": "6d8c.../face_analysis/face.jpg",
  "animal_ranking": [
    {"type": "lion", "name": "사자", "description": "강인함"},
    {"type": "wolf", "name": "늑대", "description": "지혜"}
  ]
}
```

### 3) `/api/create-share`
- Content-Type: `application/json`
- Body 필드: `display_path`, `tattoo_paths`, `lettering_path`, `style`, `original_path`, `base_url`
- Response 200
```json
{
  "success": true,
  "token": "AB12CD34",
  "share_url": "https://frontend/share/AB12CD34",
  "qr_filename": "AB12CD34_qr.png",
  "expires_at": 1732701000
}
```

### 4) `/api/post-process-tattoo`
- Content-Type: `application/json`
- Body 필드: `image_path`, `options.padding`
- Response 200
```json
{
  "success": true,
  "original_image": ".../tattoo_cat_simple_1.png",
  "processed_image": ".../tattoo_cat_simple_1_processed.png",
  "process": "square_crop"
}
```

### 5) `/api/cleanup`
- Body 필드: `force_clean` (선택)
- Response 200
```json
{"success": true, "message": "파일 정리가 완료되었습니다", "force_clean": false}
```

## Error Codes
| Code | 원인 | 조치 |
|------|------|------|
| 400 | 필수 필드 누락, 지원하지 않는 파일 형식 | 요청 데이터 검증 |
| 404 | 토큰 만료, 이미지 경로 없음 | 토큰/파일 재생성 |
| 413 | (Flask 제한) 큰 파일 업로드 | 이미지 크기 축소 |
| 429 | Gemini API rate limit | 재시도 로직 또는 API 키 확장 |
| 500 | Mediapipe/PyTorch/Gemini 내부 오류 | 서버 로그 확인 후 재실행 |
