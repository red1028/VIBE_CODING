"""제출용 소스 ZIP 생성: dist/W-CONNECT-v1.0-festa.zip (30 MiB 이하).

제외: .git, .venv, 캐시, DB, 실행 데이터(data/, demo-data/), .env, 로그, 백업, 모델 가중치, dist 자신.
포함 전 비밀정보 스캔(개인키·토큰·내부 IP·비밀번호 대입 패턴)을 수행하고, 발견 시 ZIP을 만들지 않는다.
사용법: python scripts/make_submission.py
"""
from __future__ import annotations

import hashlib
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "dist" / "W-CONNECT-v1.0-festa.zip"
LIMIT = 30 * 1024 * 1024
PREFIX = "W-CONNECT/"

EXCLUDE_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "data", "demo-data", "dist", "backups",
                "logs", "node_modules", ".mypy_cache", ".ruff_cache", "certs"}
EXCLUDE_SUFFIX = {".db", ".sqlite", ".sqlite3", ".log", ".onnx", ".pdparams", ".pyc", ".pem", ".key", ".crt", ".p12"}
EXCLUDE_NAMES = {".env", "db-wal", "db-shm"}

SECRET_PATTERNS = [
    (re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"), "개인키"),
    (re.compile(r"\b(sk|ghp|gho|xox[abp])[-_][A-Za-z0-9]{16,}"), "API 토큰"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS 키"),
    (re.compile(r"\b(10\.\d{1,3}|192\.168|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"), "내부 IP"),
    (re.compile(r"(?i)(password|passwd|secret|api_key)\s*=\s*['\"][^'\"\s]{6,}['\"]"), "비밀번호 대입"),
]
# 문서화된 가상 데모 비밀번호와 테스트 전용 값은 허용
ALLOW = ("Wconnect-demo-2026!", "Test-only-pass-2026!", "replace_with", "CHANGE_ME")
TEXT_SUFFIX = {".py", ".js", ".css", ".html", ".md", ".txt", ".json", ".yaml", ".yml", ".ini", ".toml", ".ps1", ".cmd",
               ".sh", ".conf", ".mako", ".example", ".webmanifest", ".svg", ""}


def included(p: Path) -> bool:
    rel = p.relative_to(ROOT)
    if any(part in EXCLUDE_DIRS for part in rel.parts[:-1]):
        return False
    if p.name in EXCLUDE_NAMES or p.name.startswith(".env") and p.name != ".env.example":
        return False
    if p.suffix.lower() in EXCLUDE_SUFFIX or p.name.endswith(("-wal", "-shm")):
        return False
    if rel.parts[:2] == ("docs", "screenshots") and p.name.startswith("_"):
        return False
    return p.is_file()


def scan(files: list[Path]) -> list[str]:
    found = []
    for f in files:
        if f.suffix.lower() not in TEXT_SUFFIX or f.resolve() == Path(__file__).resolve():
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if any(a in line for a in ALLOW):
                continue
            for rx, label in SECRET_PATTERNS:
                if rx.search(line):
                    found.append(f"{f.relative_to(ROOT)}:{n} {label}")
    return found


def main() -> int:
    files = sorted(p for p in ROOT.rglob("*") if included(p))
    problems = scan(files)
    if problems:
        print("비밀정보 의심 항목 발견 — ZIP을 만들지 않습니다:")
        print("\n".join("  " + x for x in problems))
        return 1
    OUT.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in files:
            z.write(f, PREFIX + f.relative_to(ROOT).as_posix())
    size = OUT.stat().st_size
    digest = hashlib.sha256(OUT.read_bytes()).hexdigest()
    print(f"생성: {OUT}  파일 {len(files)}개  {size / 1048576:.2f} MiB  sha256 {digest}")
    if size > LIMIT:
        print("30 MiB 초과")
        return 1
    with zipfile.ZipFile(OUT) as z:
        bad = [n for n in z.namelist() if re.search(r"(^|/)(\.env|\.venv|\.git|data|demo-data)(/|$)|\.(db|onnx|log)$", n)]
    if bad:
        print("제외 대상이 포함됨:", bad[:5])
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
