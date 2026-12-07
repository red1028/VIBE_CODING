"""Per-organization settings, so every agency can adapt the same tool to its environment.

Stored next to the user database (survives replacing the app folder):
  org_settings.json  — 기관명·부서·문서 꼬리말·개인정보 가리기 기본값·추가 업무 분류어
  org_template.hwpx  — the agency's own handover form (HWPX) used as the export style
"""
from __future__ import annotations
import io
import json
import os
from pathlib import Path
import re
import zipfile

DEFAULTS = {'org': '', 'dept': '', 'footer': '해빈살려 · 인계자 검토 후 활용', 'mask_default': True, 'extra_areas': ''}
MAX_TEMPLATE_BYTES = 10_000_000


def _base():
    from assistant_core import DEFAULT_DB
    return Path(os.getenv('BRIDGE_DB_PATH', str(DEFAULT_DB))).parent


def settings_path():
    return _base() / 'org_settings.json'


def template_path():
    return _base() / 'org_template.hwpx'


def load():
    try:
        stored = json.loads(settings_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        stored = {}
    result = dict(DEFAULTS)
    result.update({k: v for k, v in stored.items() if k in DEFAULTS and type(v) is type(DEFAULTS[k])})
    return result


def areas(value=None):
    """Extra work-area words: comma separated, 2~20 characters each, at most 30."""
    text = load()['extra_areas'] if value is None else value
    words = [w.strip() for w in re.split(r'[,，\n]+', text or '') if w.strip()]
    return tuple(dict.fromkeys(w for w in words if 2 <= len(w) <= 20))[:30]


def save(values):
    clean = dict(load())
    for key in ('org', 'dept', 'footer', 'extra_areas'):
        if key in values:
            text = str(values[key] or '').strip()
            if len(text) > (300 if key == 'extra_areas' else 100):
                raise ValueError('입력이 너무 깁니다. 기관명·부서·꼬리말은 100자, 업무 분류어는 300자 이내로 적어 주세요.')
            clean[key] = text
    if 'mask_default' in values:
        clean['mask_default'] = bool(values['mask_default'])
    clean['extra_areas'] = ', '.join(areas(clean['extra_areas']))
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)
    return clean


def save_template(data):
    """Accept only a real HWPX package (zip with the HWPX mimetype)."""
    if not data or len(data) > MAX_TEMPLATE_BYTES:
        raise ValueError('서식 견본은 10MB 이하의 HWPX 파일이어야 합니다.')
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if archive.read('mimetype').decode('ascii', 'ignore').strip() != 'application/hwp+zip':
                raise ValueError
            if not any(n.startswith('Contents/section') for n in archive.namelist()):
                raise ValueError
    except (zipfile.BadZipFile, KeyError, ValueError):
        raise ValueError('HWPX 서식 견본이 아닙니다. 한글에서 ‘HWPX’ 형식으로 저장한 파일을 올려 주세요.') from None
    path = template_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def clear_template():
    template_path().unlink(missing_ok=True)


def has_template():
    return template_path().is_file()


def org_label(settings=None):
    settings = settings or load()
    return ' '.join(part for part in (settings['org'], settings['dept']) if part)
