"""DEMO MODE 원클릭 실행기 (Windows/Linux 공통). start-demo.cmd(Windows) / start-demo.sh(Linux) 가 호출한다. PowerShell은 사용하지 않는다(EDR fileless 탐지 회피).

단계: 환경 점검 → 가상환경 생성 → 의존성 설치 → OCR 모델 확인 → DB 초기화(가상 데이터) → 웹 서버(127.0.0.1) 실행
옵션: --reset (데모 데이터 초기화 후 실행), --no-install (설치 단계 생략), --port 8000, --check (점검만)
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".venv"
PY = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
DATA = ROOT / "demo-data"
# 휴대용 패키지(scripts/build_portable.py): 동봉된 python/python.exe 로 실행 중이면 가상환경·설치 단계 없이 바로 실행
PORTABLE = (ROOT / "python" / "python.exe").exists() and Path(sys.executable).resolve() == (ROOT / "python" / "python.exe").resolve()
if PORTABLE:
    PY = Path(sys.executable)


def step(msg):
    print(f"\n[W-CONNECT] {msg}", flush=True)


def main():
    args = sys.argv[1:]
    port = args[args.index("--port") + 1] if "--port" in args else "8000"
    step(f"환경 점검: Python {sys.version.split()[0]} ({sys.platform})")
    if sys.version_info[:2] < (3, 11):
        raise SystemExit("Python 3.11 이상(권장 3.12)이 필요합니다")
    free = shutil.disk_usage(ROOT).free / 1e9
    print(f"  디스크 여유 {free:.1f} GB")
    if PORTABLE:
        print("  휴대용 패키지: 동봉된 Python·패키지·OCR 모델 사용 (설치·인터넷 불필요)")
    elif not PY.exists():
        step("가상환경 생성 (.venv)")
        import venv  # 휴대용(embeddable) Python에는 venv 모듈이 없어 필요할 때만 가져옴
        venv.create(VENV, with_pip=True)
    if "--no-install" not in args and not PORTABLE:
        step("의존성 설치 (최초 1회 인터넷 또는 내부 패키지 저장소 필요)")
        subprocess.run([str(PY), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", str(ROOT / "requirements.txt")], check=True)
    step("로컬 OCR 모델 확인")
    r = subprocess.run([str(PY), str(ROOT / "scripts" / "fetch_models.py")], cwd=ROOT)
    if r.returncode != 0:
        print("  ! OCR 모델 준비 실패 — OCR 없이 실행합니다(명함 직접 입력은 가능). README의 '오프라인 모델 반입' 참고")
    DATA.mkdir(exist_ok=True)
    env = dict(os.environ, APP_MODE="demo", DATA_DIR=str(DATA), DATABASE_URL=f"sqlite:///{(DATA / 'wconnect.db').as_posix()}",
               DEMO_PASSWORD=os.environ.get("DEMO_PASSWORD", "Wconnect-demo-2026!"), PYTHONIOENCODING="utf-8")
    if "--reset" in args:
        step("데모 데이터 초기화")
        subprocess.run([str(PY), str(ROOT / "scripts" / "reset_demo.py")], cwd=ROOT, env=env, check=True)
    if "--check" in args:
        step("점검 완료")
        return
    step(f"서버 시작 → 브라우저에서 http://127.0.0.1:{port} 접속 (종료: Ctrl+C)")
    print("  시연 계정: admin / ax_a / ax_b / other_c   비밀번호: " + env["DEMO_PASSWORD"])
    print("  샘플 명함: samples/cards/*.png, *.pdf (모두 가상 데이터)")
    try:
        subprocess.run([str(PY), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", port], cwd=ROOT, env=env)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
