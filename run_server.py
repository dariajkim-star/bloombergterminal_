"""프리뷰 런처용 진입점 — 어느 cwd에서 실행돼도 프로젝트 루트를 sys.path에 넣는다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import uvicorn

if __name__ == "__main__":
    uvicorn.run("backend.main:app", port=8600)
