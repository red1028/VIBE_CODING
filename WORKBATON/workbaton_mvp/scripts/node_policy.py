"""Security floor for the Node runtime shipped inside the distribution (assets/kordoc/node.exe).

The bundled node.exe runs on public-sector PCs and parses received HWPX files, so a release
must never carry a Node build with known, already-patched vulnerabilities.

Single source of truth: update MINIMUM_PATCHED whenever Node.js publishes a security release
(https://nodejs.org/en/blog/vulnerability). Release lines that are not listed (EOL lines such
as 20.x, odd non-LTS lines, or new lines not yet reviewed) are rejected.

Usage (build PC): python scripts/node_policy.py <assets/kordoc/manifest.json | node.exe>
"""
import json
from pathlib import Path
import re
import subprocess
import sys

POLICY_DATE = '2026-10-21'
ADVISORY = 'https://nodejs.org/en/blog/vulnerability/october-2026-security-releases'
# Node.js 2026-11-11 security release was pre-announced (HIGH, 22/24/26): raise these when it ships.
MINIMUM_PATCHED = {
    22: (22, 23, 4),
    24: (24, 22, 1),
    26: (26, 12, 1),
}
RECOMMENDED_LINE = 24  # Line validated with kordoc (Mac v24.22.2).


def parse(version):
    match = re.fullmatch(r'v?(\d+)\.(\d+)\.(\d+)', (version or '').strip())
    if not match:
        raise ValueError(f'Node 버전을 알 수 없습니다: {version!r}')
    return tuple(int(part) for part in match.groups())


def _text(parts):
    return '.'.join(map(str, parts))


def check(version):
    """Return the parsed version, or raise ValueError when it must not be shipped."""
    parsed = parse(version)
    minimum = MINIMUM_PATCHED.get(parsed[0])
    lines = ', '.join(f'{major}.x ≥ {_text(floor)}' for major, floor in sorted(MINIMUM_PATCHED.items()))
    if minimum is None:
        raise ValueError(f'Node {_text(parsed)}: 배포 허용 계열이 아닙니다(지원 종료·비LTS·미검토). '
                         f'허용: {lines} (기준 {POLICY_DATE}). 권장: Node {RECOMMENDED_LINE} LTS 최신 패치판.')
    if parsed < minimum:
        raise ValueError(f'Node {_text(parsed)}: 알려진 보안 취약점이 남은 버전입니다. '
                         f'{parsed[0]}.x는 {_text(minimum)} 이상이 필요합니다(기준 {POLICY_DATE}, {ADVISORY}).')
    return parsed


def version_of(path):
    """Version from a prepared kordoc manifest.json, or by running a node executable."""
    path = Path(path)
    if path.suffix.lower() == '.json':
        return json.loads(path.read_text(encoding='utf-8')).get('node_version')
    return subprocess.check_output([str(path.resolve()), '--version'], text=True, timeout=30).strip()


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        found = version_of(sys.argv[1])
        check(found)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f'[배포 차단] {error}')
    print(f'Node {found}: 보안 기준 통과 (기준 {POLICY_DATE})')
