"""Build a submission PDF (e.g. 구동안내서) from Markdown. Development PC only.

Usage: python scripts/build_doc_pdf.py docs/구동안내서.md out.pdf [chrome_path]
HTML comes from the bundled kordoc renderHtml; Chrome/Edge prints it to A4 PDF.
Nothing is downloaded. Not part of the shipped product.
"""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CSS = '''
@page { size: A4; margin: 16mm 15mm 16mm 15mm; }
body { font-family: "Malgun Gothic", "Apple SD Gothic Neo", "Noto Sans KR", sans-serif; font-size: 10.2pt; line-height: 1.55; color: #1b2430; }
h1 { font-size: 17pt; border-bottom: 2px solid #1f3b63; padding-bottom: 6px; margin: 0 0 8px; color: #13294b; }
h2 { font-size: 12.5pt; margin: 14px 0 6px; padding: 4px 8px; background: #e8eef6; border-left: 4px solid #1f3b63; color: #13294b; page-break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 4px 0 8px; page-break-inside: auto; }
th, td { border: 1px solid #9aa8ba; padding: 4px 6px; vertical-align: top; font-size: 9.4pt; }
th { background: #eef3f9; }
tr { page-break-inside: avoid; }
p, li { margin: 3px 0; }
code { font-size: 9pt; background: #f2f4f7; padding: 0 3px; }
'''
CHROMES = ('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
           r'C:\Program Files\Google\Chrome\Application\chrome.exe',
           r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')


def main(source, output, chrome=None):
    chrome = chrome or next((c for c in CHROMES if Path(c).exists()), None) or shutil.which('chromium')
    if not chrome:
        raise SystemExit('Chrome 또는 Edge 경로를 세 번째 인자로 지정하세요.')
    bundle = ROOT / 'assets' / 'kordoc'
    node = bundle / ('node.exe' if sys.platform == 'win32' else 'node')
    engine = (bundle / 'node_modules' / 'kordoc' / 'dist' / 'index.js').resolve().as_uri()
    markdown = Path(source).read_text(encoding='utf-8')
    with tempfile.TemporaryDirectory() as folder:
        script = Path(folder) / 'render.mjs'
        script.write_text(f'''const {{ renderHtml }} = await import({json.dumps(engine)});
import {{ readFileSync, writeFileSync }} from 'node:fs';
const md = readFileSync(process.argv[2], 'utf-8');
writeFileSync(process.argv[3], renderHtml(md, {{ pageSize: 'A4', extraCss: {json.dumps(CSS)} }}));''', encoding='utf-8')
        html = Path(folder) / 'doc.html'
        subprocess.run([str(node), str(script), str(Path(source).resolve()), str(html)], check=True)
        subprocess.run([chrome, '--headless', '--disable-gpu', '--no-pdf-header-footer',
                        f'--print-to-pdf={Path(output).resolve()}', html.as_uri()], check=True,
                       capture_output=True, timeout=120)
    print(output)


if __name__ == '__main__':
    main(*sys.argv[1:4])
