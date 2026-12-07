"""Optional pinned local HWP/HWPX reader. OCR and runtime downloads are disabled."""
from __future__ import annotations
import json
import os
import platform
import sys
from pathlib import Path
import subprocess
import tempfile

VERSION = '4.24.47'
MAX_RESULT_BYTES = 40_000_000


def _configuration(mode=None):
    # mode='auto' lets the HWPX writer locate the bundle even when reading uses the builtin parser.
    mode = mode or os.getenv('BRIDGE_HANGUL_READER', 'auto')
    if mode == 'builtin':
        return None
    if mode not in ('auto', 'kordoc'):
        raise ValueError('한글 문서 읽기 방식은 auto, builtin, kordoc 중 하나여야 합니다.')
    node, package = os.getenv('BRIDGE_KORDOC_NODE'), os.getenv('BRIDGE_KORDOC_PACKAGE')
    if not node and not package:
        bundle = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1])) / 'assets/kordoc'
        if not bundle.is_dir():
            if mode == 'kordoc':
                raise ValueError('고정 kordoc 번들이 없습니다. 빌드 PC에서 준비해 주세요.')
            return None
        try:
            manifest = json.loads((bundle / 'manifest.json').read_text(encoding='utf-8'))
            if not isinstance(manifest, dict):
                raise ValueError('kordoc 번들 manifest 형식이 올바르지 않습니다.')
            if manifest.get('system') != platform.system() or manifest.get('machine') != platform.machine():
                raise ValueError('현재 운영체제·아키텍처와 kordoc 번들이 다릅니다.')
        except OSError:
            raise ValueError('kordoc 번들 준비가 완료되지 않았습니다.') from None
        node, package = bundle / ('node.exe' if os.name == 'nt' else 'node'), bundle / 'node_modules/kordoc'
    if not node or not package:
        raise ValueError('kordoc의 내장 Node와 패키지 경로를 모두 지정해야 합니다.')
    node, package = Path(node), Path(package)
    if not node.is_file() or not (package / 'dist/index.js').is_file():
        raise ValueError('고정 kordoc 실행 자원이 없습니다. 준비·빌드 환경에서 구성해 주세요.')
    try:
        # npm writes UTF-8; Korean Windows defaults to cp949 and kordoc's package.json has '—'.
        version = json.loads((package / 'package.json').read_text(encoding='utf-8'))['version']
    except (OSError, ValueError, KeyError, TypeError):
        raise ValueError('kordoc 버전 정보를 확인하지 못했습니다.') from None
    if version != VERSION:
        raise ValueError(f'검증 대상 kordoc {VERSION}과 설치 버전이 다릅니다.')
    return node, package


def _resolve_configuration():
    try:
        return _configuration(), None
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        if os.getenv('BRIDGE_HANGUL_READER', 'auto') != 'auto':
            raise ValueError(str(exc)) from None
        return None, f'kordoc 자원 사용 불가: {exc}'


def configuration():
    return _resolve_configuration()[0]


def configuration_warning():
    return _resolve_configuration()[1]


def enabled_for(suffix):
    # A minimal HWP fixture is not accepted by kordoc yet. Preserve the tested
    # HWP reader until representative real-file compatibility is established.
    if suffix == '.hwp' and os.getenv('BRIDGE_HANGUL_READER', 'auto') == 'auto':
        return False
    return configuration() is not None


def result_blocks(result):
    if not isinstance(result, dict) or not result.get('success') or not isinstance(result.get('blocks'), list):
        raise ValueError('kordoc이 문서를 읽지 못했습니다. 파일 형식·암호·손상을 확인하세요.')
    mode = (result.get('metadata') or {}).get('pageMode')
    output = []
    def walk(blocks, prefix=''):
        for number, block in enumerate(blocks, 1):
            if not isinstance(block, dict):
                continue
            page = block.get('pageNumber')
            where = f'{page}쪽' if isinstance(page, int) and mode == 'layout' else f'섹션 {page} (쪽 근사)' if isinstance(page, int) else '쪽 미확인'
            location = f'kordoc {VERSION} · {where} · {prefix}블록 {number}'
            table = block.get('table') if block.get('type') == 'table' else None
            if isinstance(table, dict):
                cells = table.get('cells', [])
                if not isinstance(cells, list):
                    continue
                for row_number, row in enumerate(cells, 1):
                    if not isinstance(row, list):
                        continue
                    # One whole row retains adjacent labels and values together.
                    values, nested = [], []
                    for col_number, cell in enumerate(row, 1):
                        if not isinstance(cell, dict):
                            continue
                        inner = cell.get('blocks')
                        text = ('\n'.join(str(child.get('text') or '') for child in inner if isinstance(child, dict) and child.get('type') != 'table') if isinstance(inner, list) and inner else str(cell.get('text') or '')).strip()
                        if text:
                            span = ''
                            if cell.get('rowSpan', 1) > 1 or cell.get('colSpan', 1) > 1:
                                span = f' [병합 {cell.get("rowSpan", 1)}행×{cell.get("colSpan", 1)}열]'
                            header = ''
                            if row_number > 1 and cells and col_number <= len(cells[0]):
                                heading = cells[0][col_number - 1]
                                label = str(heading.get('text') or '').strip() if isinstance(heading, dict) else ''
                                if label and len(label) <= 60:
                                    header = f' (첫행: {label})'
                            values.append(f'{col_number}열{header}{span}: {text}')
                        if isinstance(inner, list):
                            nested.append(([child for child in inner if isinstance(child, dict) and child.get('type') == 'table'], f'{prefix}표 {number} {row_number}행 {col_number}열 / '))
                    if values:
                        output.append((f'{location} · 표 {row_number}행', ' | '.join(values)))
                    for children, path in nested:
                        walk(children, path)
            else:
                text = block.get('text')
                if isinstance(text, str) and text.strip():
                    output.append((location, text.strip()))
                if isinstance(block.get('children'), list):
                    walk(block['children'], f'{prefix}블록 {number} / ')
            if isinstance(block.get('footnoteBlocks'), list):
                walk(block['footnoteBlocks'], f'{prefix}각주 / ')
    walk(result['blocks'])
    if not output:
        raise ValueError('kordoc에서 텍스트를 추출하지 못했습니다. 이미지 글자는 이 경로의 인식 대상이 아닙니다.')
    return output


def read_kordoc(data, suffix):
    config = configuration()
    if config is None:
        raise ValueError('kordoc 실행 자원이 구성되지 않았습니다.')
    if suffix not in ('.hwp', '.hwpx') or len(data) > 15_000_000:
        raise ValueError('한글 문서 형식 또는 15MB 처리 한도를 확인하세요.')
    node, package = config
    env = os.environ.copy()
    env['KORDOC_OFFLINE'] = '1'
    with tempfile.TemporaryDirectory(prefix='workbaton-kordoc-') as folder:
        source = Path(folder) / ('input' + suffix)
        source.write_bytes(data)
        result_path = Path(folder) / 'result.json'
        try:
            with result_path.open('wb') as output:
                subprocess.run([str(node.resolve()), '--max-old-space-size=1024',
                                str(Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[1])) / 'app/kordoc_bridge.mjs'), str((package / 'dist/index.js').resolve()), str(source)],
                               stdout=output, stderr=subprocess.DEVNULL, env=env, check=True, timeout=60,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if result_path.stat().st_size > MAX_RESULT_BYTES:
                raise ValueError('한글 문서 추출 결과가 처리 한도를 초과했습니다.')
            return result_blocks(json.loads(result_path.read_text(encoding='utf-8')))
        except subprocess.TimeoutExpired:
            raise ValueError('한글 문서 읽기 60초 한도를 초과했습니다. 문서를 나눠 등록해 주세요.') from None
        except (subprocess.CalledProcessError, OSError, json.JSONDecodeError):
            raise ValueError('kordoc 실행에 실패했습니다. 실행 자원·문서 형식을 확인하세요.') from None
