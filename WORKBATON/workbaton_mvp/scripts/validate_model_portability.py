"""Run the main AI features on one GGUF model and record the result (model portability).

Usage:  python scripts/validate_model_portability.py <model.gguf> [results.json]
Runs with the bundled llama.cpp engine on synthetic demo data only: brief and
detailed grounded answers for the demo questions, and AI classification of every
demo evidence. Appends one entry per model to the results JSON. Offline.
"""
from datetime import date, datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app'))


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def main(model, output):
    os.environ['BRIDGE_LOCAL_MODEL'] = str(Path(model).resolve())
    from ai_provider import AIError
    from demo import DEMO_QUESTIONS, sample_documents
    from engine import extract
    from local_ai import LocalAI, CATEGORIES, AnswerStream, classify_evidences, prompt_format, release_model
    config = LocalAI.bundled()
    evidences, _ = extract(sample_documents(date(2026, 11, 7)))
    started = time.monotonic()
    answers = []
    for detail in ('brief', 'detailed'):
        for question in DEMO_QUESTIONS:
            begin, first = time.monotonic(), None
            stream = AnswerStream(question, evidences, config, detail)
            try:
                for _ in stream:
                    first = first or time.monotonic() - begin
                status, text = 'ok', stream.text
            except AIError as exc:
                status, text = 'rejected', str(exc)
            answers.append({'detail': detail, 'question': question, 'status': status,
                            'first_text_seconds': round(first or 0, 2), 'seconds': round(time.monotonic() - begin, 2),
                            'answer': text})
    begin = time.monotonic()
    try:
        classified = classify_evidences(evidences, config, strategy='full')
        classification = {'status': 'ok', 'items': len(classified), 'seconds': round(time.monotonic() - begin, 2),
                          'categories': {c: sum(e.category == c for e in classified) for c in CATEGORIES}}
    except AIError as exc:
        classification = {'status': 'failed', 'error': str(exc), 'seconds': round(time.monotonic() - begin, 2)}
    release_model()
    ok = sum(a['status'] == 'ok' for a in answers)
    entry = {'model_file': Path(model).name, 'model_sha256': sha256(model), 'prompt_format': prompt_format(config),
             'engine': 'llama.cpp b12140 CPU', 'threads': config.threads, 'machine': f'{platform.system()} {platform.machine()}',
             'measured_at': datetime.now().isoformat(timespec='seconds'), 'data': f'합성 모의데이터 {len(sample_documents(date(2026, 11, 7)))}개 파일 · 근거 {len(evidences)}건',
             'answers_ok': f'{ok}/{len(answers)}', 'classification': classification,
             'total_seconds': round(time.monotonic() - started, 1), 'answers': answers}
    results = json.loads(Path(output).read_text(encoding='utf-8')) if Path(output).exists() else []
    results = [r for r in results if r.get('model_sha256') != entry['model_sha256']] + [entry]
    Path(output).write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: entry[k] for k in ('model_file', 'prompt_format', 'answers_ok', 'classification', 'total_seconds')},
                     ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else str(ROOT / 'assets' / 'validation' / 'model_portability.json'))
