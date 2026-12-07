"""가상 샘플 명함으로 OCR + 항목 추출 정확도를 측정한다(실측값, 가상 데이터 기준).

사용법: python scripts/ocr_eval.py [--verbose]
결과: docs/OCR_EVAL.json  (항목별 정답 일치율)
주의: 합성(가상) 명함 이미지 기준이며 실제 명함의 인식률을 의미하지 않는다.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from app import imaging, ocr  # noqa: E402
from app.extract import extract  # noqa: E402


def norm(s: str) -> str:
    return re.sub(r"\s+", "", s or "").casefold()


def main(verbose: bool = False) -> dict:
    manifest = json.loads((ROOT / "samples" / "manifest.json").read_text(encoding="utf-8"))
    engine = ocr.default_engine()
    if not engine:
        raise SystemExit("OCR 엔진 없음")
    total = hit = 0
    per_field: dict[str, list[int]] = {}
    rows = []
    t0 = time.perf_counter()
    for key, item in manifest.items():
        if "expect" not in item:
            continue
        im = imaging.decode((ROOT / "samples" / item["file"]).read_bytes())
        proc = im if "--raw" in sys.argv else imaging.preprocess(im)[0]
        _, lines = ocr.recognize_image(proc, engine)
        fields, _ = extract(lines)
        res = {}
        for f, exp in item["expect"].items():
            ok = norm(fields.get(f, "")) == norm(exp)
            per_field.setdefault(f, [0, 0])
            per_field[f][0] += ok
            per_field[f][1] += 1
            total += 1
            hit += ok
            res[f] = {"expected": exp, "got": fields.get(f, ""), "ok": ok}
        rows.append({"sample": key, "fields": res})
        if verbose:
            print("==", key, [x["text"] for x in lines])
            for f, r in res.items():
                if not r["ok"]:
                    print("   MISS", f, "expected", r["expected"], "got", r["got"])
    out = {
        "engine": engine, "samples": len(rows), "fields_total": total, "fields_correct": hit,
        "accuracy": round(hit / total, 4) if total else 0, "seconds": round(time.perf_counter() - t0, 1),
        "per_field": {k: {"correct": v[0], "total": v[1]} for k, v in sorted(per_field.items())},
        "note": "가상(합성) 명함 이미지 기준 측정값. 실제 명함 인식 정확도로 해석하지 말 것.", "detail": rows,
    }
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "OCR_EVAL.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"engine={engine} samples={len(rows)} fields={hit}/{total} accuracy={out['accuracy']:.1%} ({out['seconds']}s)")
    return out


if __name__ == "__main__":
    main("--verbose" in sys.argv)
