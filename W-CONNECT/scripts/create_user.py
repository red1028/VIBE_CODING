"""사용자(최초 관리자 포함) 생성 CLI. 운영 모드에는 데모 계정이 없으므로 이 스크립트로 첫 관리자를 만든다.
사용법: python scripts/create_user.py --username admin01 --name "홍길동" --dept AX --dept-name AX추진부 --admin
비밀번호는 입력 프롬프트(화면 비표시)로 받는다. 정책: 10자 이상, 영문·숫자·특수문자 포함.
"""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.db import Base, Department, SessionLocal, User, engine  # noqa: E402
from app.security import audit, check_password_policy, hash_password  # noqa: E402


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--username", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--dept", required=True, help="부서 코드")
    p.add_argument("--dept-name", default="")
    p.add_argument("--admin", action="store_true")
    p.add_argument("--password-stdin", action="store_true", help="표준입력 첫 줄에서 비밀번호를 읽음(자동화용)")
    a = p.parse_args()
    if a.password_stdin:
        pw = sys.stdin.readline().rstrip("\r\n")
    else:
        pw = getpass.getpass("비밀번호: ")
        if pw != getpass.getpass("비밀번호 확인: "):
            raise SystemExit("비밀번호가 일치하지 않습니다")
    try:
        check_password_policy(pw)
    except Exception as e:  # HTTPException
        raise SystemExit(getattr(e, "detail", str(e)))
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.username == a.username)):
            raise SystemExit("이미 존재하는 사용자입니다")
        d = db.scalar(select(Department).where(Department.code == a.dept))
        if not d:
            d = Department(code=a.dept, name=a.dept_name or a.dept)
            db.add(d)
            db.flush()
        u = User(username=a.username, display_name=a.name, department_id=d.id,
                 role="ADMIN" if a.admin else "USER", password_hash=hash_password(pw))
        db.add(u)
        db.flush()
        audit(db, None, "ADMIN_USER_CREATE_CLI", "user", u.id, detail=f"{a.username} {u.role}")
        db.commit()
    print(f"생성 완료: {a.username} ({'ADMIN' if a.admin else 'USER'})")


if __name__ == "__main__":
    main()
