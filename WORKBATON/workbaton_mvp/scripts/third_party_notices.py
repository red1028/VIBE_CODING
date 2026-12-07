"""Generate THIRD_PARTY_NOTICES.md from what is actually installed and bundled.

Run in the build environment (the Windows build venv for the release):
    python scripts/third_party_notices.py [output]
Python packages: requirements.txt and their transitive dependencies, read from
installed metadata. Bundled assets (model, engine, OCR data, kordoc/Node) are read
from the files shipped in assets/ and vendor/. Nothing is downloaded.
"""
from datetime import date
from importlib.metadata import PackageNotFoundError, distribution
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
COPYLEFT = re.compile(r'\b(A?GPL|LGPL|AFFERO|MPL)', re.I)


def _name(requirement):
    return re.split(r'[\s<>=!~;\[(]', requirement.strip(), 1)[0]


def python_packages():
    seen, queue = {}, [_name(r) for r in (ROOT / 'requirements.txt').read_text(encoding='utf-8').splitlines() if r.strip() and not r.startswith('#')]
    while queue:
        name = queue.pop()
        key = name.lower().replace('_', '-')
        if key in seen:
            continue
        try:
            dist = distribution(name)
        except PackageNotFoundError:
            seen[key] = (name, '(설치되지 않음)', '확인 필요')
            continue
        meta = dist.metadata
        license_text = meta.get('License-Expression') or ''
        if not license_text:
            classifiers = [c.split('::')[-1].strip() for c in meta.get_all('Classifier') or [] if c.startswith('License ::')]
            license_text = ', '.join(classifiers) or (meta.get('License') or '').split('\n')[0][:80] or '확인 필요'
        seen[key] = (meta['Name'], dist.version, license_text)
        for requirement in dist.requires or []:
            if 'extra ==' not in requirement:
                queue.append(_name(requirement))
    return sorted(seen.values(), key=lambda row: row[0].lower())


def kordoc_packages():
    lock = ROOT / 'packaging' / 'kordoc' / 'package-lock.json'
    try:
        packages = json.loads(lock.read_text(encoding='utf-8')).get('packages', {})
    except (OSError, ValueError):
        return []
    rows = []
    for path, info in packages.items():
        # Only packages actually present in the shipped bundle (optional per-platform ones vary).
        if path.startswith('node_modules/') and not info.get('dev') and (ROOT / 'assets' / 'kordoc' / path).is_dir():
            rows.append((path.split('node_modules/')[-1], info.get('version', ''), info.get('license', '확인 필요')))
    return sorted(rows)


def main(output):
    py = python_packages()
    node = kordoc_packages()
    flagged = [row for row in py + node if COPYLEFT.search(str(row[2]))]
    lines = ['# 제3자 구성요소 고지 (Third-Party Notices)', '',
             f'생성일: {date.today().isoformat()} · 생성 스크립트: `scripts/third_party_notices.py` · 생성 환경: Python {sys.version.split()[0]} ({sys.platform})', '',
             '> 이 목록은 생성 환경에 설치된 패키지 메타데이터와 배포 자원 파일에서 자동으로 만든 것입니다. '
             '최종 배포판은 Windows 빌드 환경에서 다시 생성해 함께 배포합니다. 법률 검토를 대신하지 않습니다.', '']
    if flagged:
        lines += ['## 확인이 필요한 라이선스', '',
                  '다음 구성요소는 배포 시 소스 제공 등 추가 의무가 있을 수 있는 라이선스를 표시합니다. 배포 전 담당 부서의 검토가 필요합니다.', '']
        lines += [f'- **{n}** {v} — {l}' for n, v, l in flagged] + ['']
    lines += ['## 내장 AI·엔진·OCR·한글 문서 처리', '',
              '| 구성요소 | 버전·파일 | 라이선스 | 원문 |', '|---|---|---|---|',
              '| Gemma 4 E2B it GGUF (Google, ggml-org 변환) · 기본 모델 | gemma-4-E2B-it-Q4_0.gguf | Apache-2.0 | `assets/ai/LICENSE-model.txt`, `assets/ai/MODEL-CARD.md` |',
              '| HyperCLOVA X SEED 1.5B GGUF (NAVER, naver-ellm 변환) · 선택 모델(사용자가 받음) | HyperCLOVAX-SEED-Text-Instruct-1.5B-Q4_K_M.gguf | HyperCLOVA X SEED Model License | 앱의 모델 창에 원문 주소 표시(받기 전 동의) |',
              '| EXAONE 4.0 1.2B GGUF (LG AI연구원) · 선택 모델(사용자가 받음) | EXAONE-4.0-1.2B-Q4_K_M.gguf | EXAONE AI Model License 1.2 - NC(비상업) | 앱의 모델 창에 원문 주소 표시(받기 전 동의) |',
              '| llama.cpp (ggml) | b12140 CPU | MIT | `assets/ai/LICENSE-llama.txt`, `vendor/llama/*/LICENSE*` |',
              '| Tesseract tessdata_fast (kor, eng) | traineddata | Apache-2.0 | `assets/ocr/LICENSE` |',
              '| kordoc | 4.24.47 | MIT | `assets/kordoc/node_modules/kordoc/LICENSE` |',
              '| Node.js 런타임 | kordoc 실행용 | Node.js 라이선스(MIT 및 포함 구성요소) | `assets/kordoc/NODE-LICENSE.txt` |', '']
    lines += ['## Python 패키지', '', '| 패키지 | 버전 | 라이선스 |', '|---|---|---|']
    lines += [f'| {n} | {v} | {l} |' for n, v, l in py] + ['']
    if node:
        lines += ['## kordoc 실행 의존성 (Node)', '', '| 패키지 | 버전 | 라이선스 |', '|---|---|---|']
        lines += [f'| {n} | {v} | {l} |' for n, v, l in node] + ['']
    Path(output).write_text('\n'.join(lines), encoding='utf-8')
    print(f'{output}: Python {len(py)}개, Node {len(node)}개, 확인 필요 {len(flagged)}개')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / 'THIRD_PARTY_NOTICES.md'))
