"""Run real local inference on synthetic evidence; never read user documents."""
import json
import platform
import subprocess
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))
from engine import Evidence
from local_ai import LocalAI, classify_evidences, local_answer, prepare_model, release_model
from resident_ai import ENGINE, inference_stats
import local_ai


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    config = LocalAI.bundled()
    result = {'platform': platform.platform(), 'model': config.model.name,
              'engine': str(config.server_executable.relative_to(ROOT)), 'synthetic_only': True}
    evidence = Evidence('E-windows-synthetic', 'synthetic.txt', '1행',
                        '월간 보고서 제출 마감일은 2026년 11월 12일입니다. 담당자는 김테스트입니다.', '기타')
    try:
        started = time.monotonic()
        prepare_model(config)
        result['startup_seconds'] = round(time.monotonic() - started, 3)
        port = ENGINE._port
        result['port'] = port
        if sys.platform == 'win32':
            command = (f'$listener = Get-NetTCPConnection -State Listen -LocalPort {port} -ErrorAction Stop; '
                       '$engineProcessId = @($listener)[0].OwningProcess; '
                       'Get-NetTCPConnection -State Listen | Where-Object OwningProcess -eq $engineProcessId | '
                       'Select-Object LocalAddress,LocalPort,OwningProcess | ConvertTo-Json -Compress')
            listeners = json.loads(subprocess.check_output(
                ['powershell', '-NoProfile', '-NonInteractive', '-Command', command],
                encoding='utf-8', creationflags=subprocess.CREATE_NO_WINDOW))
            listeners = listeners if isinstance(listeners, list) else [listeners]
            result['listeners'] = listeners
            if not listeners or any(item['LocalAddress'] != '127.0.0.1' for item in listeners):
                raise RuntimeError('Native engine has a listener outside 127.0.0.1')
        print(json.dumps({'ready': True, 'port': port}), flush=True)
        try:
            ENGINE._opener.open(f'http://127.0.0.1:{port}/completion', timeout=3)
        except Exception as exc:
            result['unauthenticated_status'] = getattr(exc, 'code', None)
        if result.get('unauthenticated_status') != 401:
            raise RuntimeError('Unauthenticated request was not rejected with HTTP 401')
        answers = []
        for question, expected in [('월간 보고서 마감일은 언제인가요?', '12'),
                                   ('월간 보고서 담당자는 누구인가요?', '김테스트')]:
            answer, hits = local_answer(question, [evidence], config)
            if expected not in answer or '[E-windows-synthetic]' not in answer or not hits:
                raise RuntimeError('Synthetic answer did not contain the expected fact and citation')
            answers.append({'question': question, 'answer': answer, 'metrics': inference_stats()})
            print(json.dumps(answers[-1], ensure_ascii=False), flush=True)
        result['answers'] = answers
        original_generate = local_ai.generate
        def capture_classification(*args, **kwargs):
            raw = original_generate(*args, **kwargs)
            result.setdefault('classification_raw', []).append(raw)
            print(json.dumps({'classification_raw': raw}, ensure_ascii=False), flush=True)
            return raw
        with patch('local_ai.generate', side_effect=capture_classification):
            classified = classify_evidences([evidence], config)
            batch = [Evidence('E-batch-1', 'synthetic.txt', '2행', '보고서 제출 기한은 2026년 11월 15일입니다.', '기타'),
                     Evidence('E-batch-2', 'synthetic.txt', '3행', '구매 업무 담당자는 이테스트입니다.', '기타'),
                     Evidence('E-batch-3', 'synthetic.txt', '4행', '신청서를 작성한 다음 팀장 결재를 받고 접수합니다.', '기타')]
            categories = [item.category for item in classify_evidences(batch, config)]
            result['batch_classification'] = categories
            if categories != ['일정', '담당', '절차']:
                raise RuntimeError('Synthetic batch classification did not match the expected categories')
        result['classification'] = classified[0].category
        if result['classification'] != '일정':
            raise RuntimeError('Synthetic deadline was not classified as a schedule')
        result['passed'] = True
    except Exception as exc:
        result.update(passed=False, error=str(exc))
        raise
    finally:
        release_model()
        result['stopped'] = not ENGINE.status()['running']
        target = 'windows' if sys.platform == 'win32' else 'macos'
        output = ROOT / f'.runtime/qwen38-{target}-validation.json'
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'passed': result.get('passed', False), 'stopped': result['stopped']}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
