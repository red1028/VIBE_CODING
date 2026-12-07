"""운영 스크립트 검증: 백업→데이터 손상→복원 왕복, 데모 초기화."""
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(script, *args, data):
    env = dict(os.environ, APP_MODE="demo", DATA_DIR=str(data), PYTHONIOENCODING="utf-8",
               DATABASE_URL=f"sqlite:///{(data / 'wconnect.db').as_posix()}")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / script), *args], cwd=ROOT, env=env,
                          capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return r


def count(data, table):
    c = sqlite3.connect(data / "wconnect.db")
    try:
        return c.execute(f"select count(*) from {table}").fetchone()[0]
    finally:
        c.close()


def test_backup_restore_roundtrip(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    run("reset_demo.py", data=data)
    (data / "images").mkdir(exist_ok=True)
    (data / "images" / "x.bin").write_bytes(b"img")
    n = count(data, "contacts")
    assert n >= 9
    out = run("backup.py", "backup", "--out", str(tmp_path / "bk"), data=data).stdout
    zips = list((tmp_path / "bk").glob("wconnect-*.zip"))
    assert len(zips) == 1, out
    c = sqlite3.connect(data / "wconnect.db")
    c.execute("delete from contact_tags")
    c.execute("delete from favorites")
    c.execute("update contacts set memo='손상'")
    c.commit()
    c.close()
    (data / "images" / "x.bin").unlink()
    run("backup.py", "restore", str(zips[0]), data=data)
    assert count(data, "contacts") == n
    assert count(data, "contacts where memo='손상'") == 0
    assert (data / "images" / "x.bin").read_bytes() == b"img"


def test_alembic_upgrade_matches_models(tmp_path):
    env = dict(os.environ, APP_MODE="demo", DATA_DIR=str(tmp_path), PYTHONIOENCODING="utf-8",
               DATABASE_URL=f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    for args in (["upgrade", "head"], ["check"], ["downgrade", "base"], ["upgrade", "head"]):
        r = subprocess.run([sys.executable, "-m", "alembic", *args], cwd=ROOT, env=env, capture_output=True,
                           text=True, encoding="utf-8")
        assert r.returncode == 0, r.stderr


def test_create_user_cli(tmp_path):
    env = dict(os.environ, APP_MODE="demo", DATA_DIR=str(tmp_path), PYTHONIOENCODING="utf-8",
               DATABASE_URL=f"sqlite:///{(tmp_path / 'u.db').as_posix()}")
    cmd = [sys.executable, str(ROOT / "scripts" / "create_user.py"), "--username", "ops01", "--name", "운영자",
           "--dept", "OPS", "--admin", "--password-stdin"]
    weak = subprocess.run(cmd, cwd=ROOT, env=env, input="short\n", capture_output=True, text=True, encoding="utf-8")
    assert weak.returncode != 0
    r = subprocess.run(cmd, cwd=ROOT, env=env, input="Ops-account-2026!\n", capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    dup = subprocess.run(cmd, cwd=ROOT, env=env, input="Ops-account-2026!\n", capture_output=True, text=True, encoding="utf-8")
    assert dup.returncode != 0
    c = sqlite3.connect(tmp_path / "u.db")
    try:
        role, h = c.execute("select role, password_hash from users where username='ops01'").fetchone()
        assert role == "ADMIN" and h.startswith("scrypt$") and "Ops-account" not in h
        assert c.execute("select count(*) from audit_logs where action='ADMIN_USER_CREATE_CLI'").fetchone()[0] == 1
    finally:
        c.close()


def test_windows_launcher_is_ascii_and_no_powershell():
    """cmd.exe는 배치 파일의 멀티바이트 문자를 잘못 해석해 엉뚱한 명령을 실행할 수 있다. PowerShell 실행기도 두지 않는다(EDR)."""
    for f in ROOT.glob("*.cmd"):
        f.read_bytes().decode("ascii")
    assert not list(ROOT.glob("*.ps1"))


def test_demo_launcher_runs_on_embeddable_python():
    """휴대용 패키지의 embeddable Python에는 venv·pip·tkinter 등이 없다. 실행기는 표준 최소 모듈만 최상위에서 가져와야 한다."""
    import ast
    tree = ast.parse((ROOT / "scripts" / "demo.py").read_text(encoding="utf-8"))
    top = {a.name.split(".")[0] for n in tree.body if isinstance(n, ast.Import) for a in n.names}
    top |= {n.module.split(".")[0] for n in tree.body if isinstance(n, ast.ImportFrom) and n.module}
    assert top <= {"__future__", "os", "shutil", "subprocess", "sys", "pathlib"}, top
    cmd = (ROOT / "start-demo.cmd").read_text(encoding="ascii")
    assert cmd.index("python\python.exe") < cmd.index("py -3.12")  # 동봉 Python 우선
