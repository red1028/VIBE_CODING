# Build this specification on Windows x64. AI artifacts are copied alongside the bundle.
from pathlib import Path
from PyInstaller.utils.hooks import collect_all
from PyInstaller.building.datastruct import Tree

root = Path(SPECPATH).parent
packages = ('streamlit', 'pymupdf', 'docx', 'openpyxl', 'olefile', 'truststore')
datas, binaries, hiddenimports = [], [], []
for package in packages:
    package_datas, package_binaries, package_imports = collect_all(package)
    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_imports
# The Streamlit script is loaded dynamically; include its imports in analysis as well.
hiddenimports += [p.stem for p in (root / 'app').glob('*.py')]
datas += [(str(root / 'assets'), 'assets'),
          (str(root / '.streamlit'), '.streamlit')]
app_sources = Tree(str(root / 'app'), prefix='app', excludes=['__pycache__', '*.pyc'])
a = Analysis([str(root / 'launch.py')], pathex=[str(root / 'app')],
             binaries=binaries, datas=datas, hiddenimports=hiddenimports)
a.datas += app_sources
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='WorkBaton',
          debug=False, strip=False, upx=False, console=True)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='WorkBaton')
