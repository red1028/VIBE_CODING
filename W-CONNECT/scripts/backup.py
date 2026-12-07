"""백업·복원 (SQLite DB + 명함 이미지).
  백업: python scripts/backup.py backup  [--out backups]
  복원: python scripts/backup.py restore backups/wconnect-YYYYmmdd-HHMMSS.zip   (서버 중지 후 실행)
PostgreSQL 운영 환경은 DB를 pg_dump/pg_restore로, 이미지 볼륨은 이 스크립트(--images-only)로 백업한다.
백업 파일에는 개인정보가 포함되므로 암호화 저장소에 보관하고 접근을 통제한다.
"""
import argparse
import sqlite3
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402


def db_path() -> Path | None:
    url = settings.database_url
    return Path(url.replace("sqlite:///", "", 1)) if url.startswith("sqlite") else None


def backup(out: Path, images_only: bool) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"wconnect-{datetime.now():%Y%m%d-%H%M%S}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        src = db_path()
        if src and not images_only:
            with tempfile.TemporaryDirectory() as td:
                tmp = Path(td) / "wconnect.db"
                a = sqlite3.connect(src)
                b = sqlite3.connect(tmp)
                a.backup(b)  # 온라인 일관성 백업
                b.close()
                a.close()
                z.write(tmp, "wconnect.db")
        elif not images_only:
            print("PostgreSQL: DB는 pg_dump -Fc 로 별도 백업하세요. 이미지만 포함합니다.")
        img = settings.image_dir
        if img.exists():
            for f in img.rglob("*"):
                if f.is_file():
                    z.write(f, "images/" + f.relative_to(img).as_posix())
    return target


def restore(src: Path) -> None:
    with zipfile.ZipFile(src) as z:
        names = z.namelist()
        for n in names:
            if n.startswith("/") or ".." in Path(n).parts:
                raise SystemExit(f"잘못된 경로가 포함된 백업입니다: {n}")
        dst = db_path()
        if "wconnect.db" in names:
            if not dst:
                raise SystemExit("현재 설정이 SQLite가 아닙니다")
            dst.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory() as td:
                tmp = Path(td) / "restore.db"
                tmp.write_bytes(z.read("wconnect.db"))
                a = sqlite3.connect(tmp)
                b = sqlite3.connect(dst)
                a.backup(b)  # WAL을 고려한 안전한 전체 교체
                b.close()
                a.close()
        for n in names:
            if n.startswith("images/") and not n.endswith("/"):
                t = settings.image_dir / n[len("images/"):]
                t.parent.mkdir(parents=True, exist_ok=True)
                t.write_bytes(z.read(n))
    print(f"복원 완료: {src}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["backup", "restore"])
    p.add_argument("file", nargs="?")
    p.add_argument("--out", default="backups")
    p.add_argument("--images-only", action="store_true")
    a = p.parse_args()
    if a.cmd == "backup":
        print(f"백업 완료: {backup(Path(a.out), a.images_only)}")
    else:
        if not a.file:
            raise SystemExit("복원할 파일을 지정하세요")
        restore(Path(a.file))


if __name__ == "__main__":
    main()
