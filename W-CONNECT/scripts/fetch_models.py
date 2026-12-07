"""로컬 OCR 한국어 인식 모델 준비(최초 1회, 인터넷 또는 승인된 내부 저장소 필요).

- 모델: PaddleOCR PP-OCRv5 korean mobile recognition (ONNX 변환본, RapidOCR 배포, Apache-2.0)
- 위치: models/ocr/korean_PP-OCRv5_rec_mobile.onnx (Git·제출 ZIP 제외)
- SHA-256 검증 후에만 설치한다. 폐쇄망에서는 --from <파일경로> 로 반입한 파일을 검증·설치한다.
- 문자 검출(det) 모델은 rapidocr 패키지에 포함되어 별도 다운로드가 없다.

사용법:
  python scripts/fetch_models.py                 # 인터넷에서 다운로드
  python scripts/fetch_models.py --from D:/반입/korean_PP-OCRv5_rec_mobile.onnx
  python scripts/fetch_models.py --check         # 설치 여부만 확인
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "korean_PP-OCRv5_rec_mobile.onnx"
SHA256 = "cd6e2ea50f6943ca7271eb8c56a877a5a90720b7047fe9c41a2e541a25773c9b"
URL = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/" + NAME
DEST = ROOT / "models" / "ocr" / NAME


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def install(src: Path) -> None:
    got = sha(src)
    if got != SHA256:
        src.unlink(missing_ok=True) if src.parent == DEST.parent else None
        raise SystemExit(f"체크섬 불일치: {got} (기대값 {SHA256})")
    DEST.parent.mkdir(parents=True, exist_ok=True)
    if src.resolve() != DEST.resolve():
        shutil.copyfile(src, DEST)
    print(f"OK  {DEST} (sha256 검증 완료)")


def main() -> None:
    args = sys.argv[1:]
    if DEST.exists() and sha(DEST) == SHA256:
        print(f"OK  이미 설치됨: {DEST}")
        return
    if "--check" in args:
        raise SystemExit("모델 없음: python scripts/fetch_models.py 실행 필요")
    if "--from" in args:
        install(Path(args[args.index("--from") + 1]))
        return
    tmp = DEST.with_suffix(".part")
    DEST.parent.mkdir(parents=True, exist_ok=True)
    print(f"다운로드: {URL}")
    try:
        urllib.request.urlretrieve(URL, tmp)
    except Exception as e:  # 사내 SSL 검사 환경 등: 시스템 curl 로 재시도
        print(f"urllib 실패({type(e).__name__}) → curl 재시도")
        curl = shutil.which("curl")
        if not curl:
            raise SystemExit("다운로드 실패. 모델 파일을 별도로 받아 --from 옵션으로 설치하세요")
        subprocess.run([curl, "-sSL", "-m", "300", "-o", str(tmp), URL], check=True)
    install(tmp)
    tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
