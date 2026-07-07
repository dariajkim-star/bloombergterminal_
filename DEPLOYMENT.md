# 배포 가이드 (내일 작업용)

프로토타입은 로컬에서 검증 완료. 배포 시 아래 옵션 중 선택.

## 옵션 1 — Docker (권장)

Tesseract를 이미지에 포함할 수 있어 OCR까지 완전 동작. Render/Railway/Fly.io/사내 서버 어디든 배포 가능.

`Dockerfile`:
```dockerfile
FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-kor \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend ./backend
COPY frontend ./frontend
COPY samples ./samples
RUN python samples/generate_samples.py

EXPOSE 8600
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8600"]
```

```bash
docker build -t ibd-research-lab .
docker run -p 8600:8600 ibd-research-lab
```

리눅스에서는 `ocr_utils.py`가 `shutil.which("tesseract")`로 자동 인식하므로 경로 수정 불필요.

## 옵션 2 — Render.com 무료 플랜

1. GitHub 저장소 푸시 (`git init` → GitHub Desktop으로 publish)
2. Render → New Web Service → 저장소 연결 → **Docker** 런타임 선택 (위 Dockerfile 사용)
3. 무료 플랜은 슬립 모드 있음 — 데모용으로 충분

## 옵션 3 — Vercel (제한적)

Vercel 서버리스는 OpenCV+Tesseract 용량 제약이 커서 **이 프로젝트에는 부적합**.
Vercel을 쓰려면 프론트만 Vercel에 올리고 백엔드는 별도 호스팅 필요 — 권장하지 않음.

## 옵션 4 — 사내망 Windows 서버

```powershell
pip install -r requirements.txt
winget install UB-Mannheim.TesseractOCR
python samples/generate_samples.py
uvicorn backend.main:app --host 0.0.0.0 --port 8600
```
방화벽 인바운드 8600 허용 후 `http://<서버IP>:8600` 접속.

## 배포 전 체크리스트

- [ ] `.gitignore`에 `__pycache__/`, `*.pyc` 포함 (완료 — 저장소 루트 참조)
- [ ] CORS `allow_origins=["*"]` → 실서비스 시 도메인 제한
- [ ] 인증 없음 — 외부 공개 시 최소 Basic Auth 또는 IP 화이트리스트 추가
- [ ] 업로드 파일 크기 제한 미설정 — 필요 시 uvicorn/nginx 레벨에서 제한
- [ ] 대용량 PDF는 페이지당 처리 (현재 단일 페이지 렌더링이라 안전)
