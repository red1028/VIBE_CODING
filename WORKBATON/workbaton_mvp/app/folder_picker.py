"""Run an OS folder dialog in a separate main-thread process, including frozen builds."""
from __future__ import annotations
import json
import os
from pathlib import Path
import subprocess
import sys


class FolderPickerError(ValueError):
    pass


def pick_folder(initial=None, timeout=300):
    if getattr(sys,'frozen',False):
        args=[sys.executable,'--pick-folder',str(initial or Path.home())]
    else:
        args=[sys.executable,str(Path(__file__).resolve()),str(initial or Path.home())]
    try:
        result=subprocess.run(args,capture_output=True,text=True,encoding='utf-8',errors='replace',
            timeout=timeout,env=dict(os.environ,PYTHONIOENCODING='utf-8'),
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired:
        raise FolderPickerError('폴더 선택 대기 시간이 끝났습니다. 다시 선택하거나 경로를 입력해 주세요.') from None
    except OSError:
        raise FolderPickerError('폴더 선택 창을 열지 못했습니다. 경로를 직접 입력할 수 있습니다.') from None
    try:
        payload=json.loads(result.stdout)
        if result.returncode or payload.get('error'):
            raise ValueError
        selected=payload['path']
        if not isinstance(selected,str):raise ValueError
        if selected and not Path(selected).is_dir():raise ValueError
        return selected
    except (ValueError,TypeError,KeyError):
        raise FolderPickerError('폴더 선택 창을 사용할 수 없습니다. 로컬 PC에서 실행 중인지 확인하거나 경로를 입력해 주세요.') from None


def dialog_main(initial=None):
    # Tk must run in the child process main thread, never in Streamlit's script thread.
    try:
        from tkinter import Tk, filedialog
        root=Tk();root.withdraw()
        try:
            root.attributes('-topmost',True)
            initial=Path(initial or Path.home()).expanduser()
            if not initial.is_dir():initial=Path.home()
            selected=filedialog.askdirectory(parent=root,title='해빈살려에서 검색할 폴더 선택',
                                             initialdir=str(initial),mustexist=True)
        finally:
            root.destroy()
        print(json.dumps({'path':str(Path(selected).resolve()) if selected else ''},ensure_ascii=True),flush=True)
        return 0
    except Exception:
        print(json.dumps({'path':'','error':'folder_dialog_unavailable'}),flush=True)
        return 1


if __name__=='__main__':
    raise SystemExit(dialog_main(sys.argv[1] if len(sys.argv)>1 else None))
