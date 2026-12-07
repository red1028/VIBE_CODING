"""Assemble the first portable release and produce a ZIP64 archive."""
import argparse
import hashlib
from importlib import metadata
import json
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = '0.5.0'  # new release; keeps the earlier v0.4.0-r1 folder untouched
NAME = f'HaebinSallyeo_v{VERSION}_Windows_x64'
RELEASE = ROOT / 'releases' / NAME


def sha256(path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(8 * 1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def prepare():
    if RELEASE.exists():
        raise FileExistsError(f'Release already exists; review it before replacing: {RELEASE}')
    manifest = json.loads((ROOT / 'assets/ai/manifest.json').read_text(encoding='utf-8'))
    built = ROOT / 'dist/WorkBaton'
    if not built.resolve().is_relative_to(ROOT.resolve()) or not RELEASE.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError('Release paths must remain inside the project')
    RELEASE.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(built), str(RELEASE))
    # The AI model is not shipped (repository size): the app gets it on request (verified) or the
    # user copies it here from USB. This folder and its note tell them what goes where.
    (RELEASE / 'models').mkdir()
    models = [dict(manifest['model'], label=manifest['model'].get('label', '기본 모델') + ' · 기본·권장')] + [
        dict(entry, label=entry.get('label', key) + ' · 선택') for key, entry in manifest.get('optional_models', {}).items()]
    (RELEASE / 'models' / '여기에_AI_모델_넣기.txt').write_text(
        '해빈살려 AI 모델 폴더\n\n'
        '인터넷이 되는 PC: 앱 왼쪽 ‘AI 모델 준비하기’에서 [인터넷에서 받기]를 누르면 자동으로 받고 확인합니다.\n'
        '인터넷이 안 되는 PC: 다른 PC에서 아래 주소의 파일을 받아 파일 이름 그대로 이 폴더에 넣은 뒤,\n'
        '앱의 ‘AI 모델 준비·선택’에서 [다시 확인]을 누르세요. 공식 파일과 같은지(SHA-256) 확인합니다.\n\n'
        + '\n'.join(f'- {m["label"]}\n  파일: {m["filename"]} ({m["size"]:,} bytes)\n  주소: {m["url"]}\n  SHA-256: {m["sha256"]}\n'
                    for m in models), encoding='utf-8-sig')
    engine = 'windows-x64-' + manifest['engine_version']
    shutil.copytree(ROOT / 'vendor/llama' / engine, RELEASE / 'vendor/llama' / engine)
    (RELEASE / 'licenses').mkdir()
    packages = []
    for distribution in sorted(metadata.distributions(), key=lambda item: item.metadata.get('Name', '')):
        name = distribution.metadata['Name']
        record = {'name': name, 'version': distribution.version,
                  'license': distribution.metadata.get('License-Expression') or distribution.metadata.get('License', ''),
                  'license_files': []}
        for file in distribution.files or []:
            relative = Path(str(file))
            if '..' in relative.parts or relative.is_absolute():
                continue
            if not (any(part.lower() == 'licenses' for part in relative.parts)
                    or relative.name.upper().startswith(('LICENSE', 'COPYING', 'NOTICE', 'AUTHORS'))):
                continue
            source = Path(distribution.locate_file(file))
            if not source.is_file():
                continue
            target = RELEASE / 'licenses' / name / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            record['license_files'].append(target.relative_to(RELEASE).as_posix())
        packages.append(record)
    python_license = Path(sys.base_prefix) / 'LICENSE.txt'
    if not python_license.is_file():
        raise FileNotFoundError('Python runtime license is required')
    shutil.copy2(python_license, RELEASE / 'licenses/PYTHON-LICENSE.txt')
    (RELEASE / 'THIRD_PARTY_PACKAGES.json').write_text(json.dumps(packages, ensure_ascii=False, indent=2), encoding='utf-8')
    (RELEASE / 'build-info.json').write_text(json.dumps({'version': VERSION, 'python': sys.version, 'ai': manifest}, indent=2), encoding='utf-8')
    shutil.copy2(ROOT / '.runtime/build-dependencies.txt', RELEASE / 'build-dependencies.txt')
    # Documents and synthetic mock data travel with the executable (submission rule ④).
    shutil.copy2(ROOT / 'README.md', RELEASE / 'README.md')
    shutil.copy2(ROOT / 'THIRD_PARTY_NOTICES.md', RELEASE / 'THIRD_PARTY_NOTICES.md')
    for guide in (ROOT / 'docs').glob('[[]구동안내서[]]*.pdf'):
        shutil.copy2(guide, RELEASE / guide.name)
    subprocess.run([sys.executable, str(ROOT / 'scripts/export_demo_data.py'), str(RELEASE / '모의데이터')], check=True)
    (RELEASE / '사용방법.txt').write_text(f'''해빈살려 v{VERSION} — Windows 포터블 배포판

1. ZIP의 전체 내용을 쓰기 가능한 로컬 폴더에 압축 해제합니다.
2. WorkBaton.exe를 실행합니다. Python·Git·별도 AI·OCR 설치는 필요하지 않습니다.
3. 처음 한 번 AI 모델(약 2.8GB)을 준비합니다. 앱 왼쪽 ‘AI 모델 준비하기’에서
   - 인터넷이 되면 [인터넷에서 받기] (받은 뒤 공식 파일과 같은지 자동 확인)
   - 폐쇄망이면 models 폴더의 ‘여기에_AI_모델_넣기.txt’대로 USB로 넣고 [다시 확인]
   모델이 없어도 문서 읽기·초안·검색·내보내기는 됩니다.
4. 브라우저가 열리면 자료를 등록하거나 예시자료로 체험합니다.
   기본 주소는 http://127.0.0.1:8501 이며 사용 중이면 8502~8510을 사용합니다.
5. 종료하려면 실행 시 열린 해빈살려 콘솔 창을 닫습니다. 브라우저 탭만 닫으면 앱은 계속 실행됩니다.

실행파일만 따로 옮기지 마세요. _internal, models, vendor 폴더가 모두 필요합니다.
처음이라면 홈의 ‘예시자료로 체험하기’ 또는 이 폴더의 ‘모의데이터’를 ‘① 자료 넣기 → 폴더째 가져오기’로 넣어 보세요.
인수인계서는 ‘출처 확인·파일 받기 → 인수인계서 내보내기’에서 HWPX(한글)·DOCX·Markdown으로 받습니다.
기능별 사용법은 앱 왼쪽 ‘사용 설명서’, 전체 안내는 README.md와 구동안내서 PDF를 확인하세요.
내장 AI의 기본 모델은 Gemma 4 E2B이며, HyperCLOVA X SEED 1.5B·EXAONE 4.0 1.2B 또는 다른 GGUF 모델로 바꿀 수 있습니다
(앱 왼쪽 ‘AI 모델 준비·선택’). 모델 파일은 배포판에 들어 있지 않습니다.
해빈살려는 [인터넷에서 받기]를 누를 때만 인터넷을 쓰며, 문서 내용은 어디로도 보내지 않습니다.
첫 AI 질문에는 모델 준비 시간이 추가되며, 다음 질문은 모델을 재사용합니다.
앱과 AI 엔진의 수신 주소는 127.0.0.1로 제한합니다.

권장 환경: Windows x64, RAM 16GB 이상, 별도 GPU 불필요, 로컬 브라우저.
원본 문서는 수정하지 않습니다. AI 답변·날짜·담당자·초안은 원문과 대조하세요.
회사 AI API는 선택 기능이며 직접 선택하고 질문하면 지정한 API로 발췌를 전송합니다.

데이터: %LOCALAPPDATA%\\BRIDGE_AI\\WorkBaton\\
업데이트 전 앱을 종료하고 위 폴더를 백업하세요. DB에는 추출한 본문이 포함될 수 있습니다.
배포 폴더와 사용자 데이터 폴더는 다릅니다. 압축 해제한 앱 폴더를 바꿔도 데이터 폴더는 유지합니다.
백업 복원은 앱 종료 후 동일 데이터 폴더에 복사합니다.

이 배포판의 검증 상태는 검증상태.json에 기록합니다.
Python이 없는 별도 PC에서 네트워크를 끄고 최초 실행·업데이트·제거 후 데이터 보존을
확인하는 최종 인수 검증은 아직 완료하지 않았습니다. 검증상태.json을 확인하세요.

모델 출처·고지: _internal/assets/ai/MODEL-NOTICE.txt 및 관련 라이선스.
Python·문서 처리·UI 의존성의 고지: licenses/ 및 THIRD_PARTY_PACKAGES.json.
전체 의존성의 상용 재배포 조건 검토 완료를 의미하지 않습니다.
''', encoding='utf-8-sig')
    (RELEASE / '검증상태.json').write_text(json.dumps({
        'version': VERSION, 'status': 'portable build',
        'separate_clean_windows_without_python': 'not tested',
        'network_physically_disconnected_first_run': 'not tested',
        'upgrade_uninstall_data_preservation': 'not tested',
        'commercial_redistribution_license_review': 'not completed',
        'frozen_executable_test': 'pending'}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(str(RELEASE), flush=True)


def archive():
    report = ROOT / '.runtime/frozen-release-validation.json'
    validation = json.loads(report.read_text(encoding='utf-8'))
    if not validation.get('passed') or not validation.get('frozen'):
        raise RuntimeError('Frozen executable must pass before archiving')
    status_file = RELEASE / '검증상태.json'
    status = json.loads(status_file.read_text(encoding='utf-8'))
    status['frozen_executable_test'] = validation
    web_report = ROOT / '.runtime/release-web-validation.json'
    if web_report.is_file():
        status['web_server_test'] = json.loads(web_report.read_text(encoding='utf-8-sig'))
    status_file.write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding='utf-8')
    for cache in (RELEASE / '_internal/app').rglob('*.pyc'):
        if not cache.resolve().is_relative_to(RELEASE.resolve()):
            raise ValueError('Cache path must remain inside the release')
        cache.unlink()
    files = sorted(path for path in RELEASE.rglob('*') if path.is_file() and path.name != 'FILES.sha256')
    (RELEASE / 'FILES.sha256').write_text('\n'.join(f'{sha256(path)}  {path.relative_to(RELEASE).as_posix()}' for path in files) + '\n', encoding='utf-8')
    archive_path = RELEASE.parent / (NAME + '.zip')
    if archive_path.exists():
        raise FileExistsError(f'Archive already exists: {archive_path}')
    with zipfile.ZipFile(archive_path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as output:
        for path in sorted(RELEASE.rglob('*')):
            if path.is_file():
                output.write(path, path.relative_to(RELEASE.parent))
    checksum = sha256(archive_path)
    archive_path.with_name(NAME + '.zip.sha256').write_text(f'{checksum}  {archive_path.name}\n', encoding='ascii')
    print(json.dumps({'archive': str(archive_path), 'bytes': archive_path.stat().st_size, 'sha256': checksum}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['prepare', 'archive'])
    args = parser.parse_args()
    prepare() if args.action == 'prepare' else archive()
