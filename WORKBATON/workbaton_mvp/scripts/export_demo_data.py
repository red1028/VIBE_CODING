"""Write the synthetic demo folder for submission (모의데이터).

Usage: python scripts/export_demo_data.py [output_dir]   (default: ./모의데이터)
The output is the mixed-format folder used in the demo video (assets/demo_folder: HWP·HWPX·PDF·
scanned PDF·XLSX·DOCX·EML in sub-folders), so selecting the 모의데이터 folder itself gives the same
11 files as the video and the 구동안내서. All files are fictional.
"""
from pathlib import Path
import shutil
import sys

FOLDER = Path(__file__).resolve().parents[1] / 'assets' / 'demo_folder'


def main(target):
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    shutil.copytree(FOLDER, target, dirs_exist_ok=True)
    count = sum(1 for p in target.rglob('*') if p.is_file())
    print(f'{target}: 시연영상과 같은 형식 혼합 자료와 안내문 {count}개를 넣었습니다.')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '모의데이터')
