"""통합 검색(초성·유사 문자열·다중 조건)과 AI 자연어 인맥 검색.

검색 대상은 contact_view()로 필드 필터링된 결과뿐이므로 공유되지 않은 필드(예: 비공개 휴대전화)는 검색되지 않는다.
"""
from __future__ import annotations

import re
from datetime import timedelta
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import llm
from .core import share_fields_of, visible_rows, views
from .db import ChangeHistory, Interaction, User, iso, utcnow
from .extract import norm_phone

CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"


def chosung(s: str) -> str:
    out = []
    for ch in s or "":
        code = ord(ch) - 0xAC00
        out.append(CHO[code // 588] if 0 <= code < 11172 else ch)
    return "".join(out)


def is_chosung_query(q: str) -> bool:
    q = q.replace(" ", "")
    return bool(q) and all(ch in CHO for ch in q)


def haystack(v: dict) -> str:
    f = v["fields"]
    parts = list(f.values()) + v.get("tags", []) + [v.get("work_memo", ""), v.get("memo", "")]
    return " ".join(p for p in parts if p).casefold()


def match_token(tok: str, v: dict, hay: str) -> bool:
    t = tok.casefold()
    if t in hay:
        return True
    digits = re.sub(r"\D", "", tok)
    if len(digits) >= 4 and digits == tok.replace("-", "").replace(" ", ""):
        return any(digits in norm_phone(v["fields"].get(k, "")) for k in ("mobile", "phone", "fax"))
    if is_chosung_query(tok):
        return any(tok in chosung(v["fields"].get(k, "")).replace(" ", "") for k in ("name", "company", "department"))
    if len(t) >= 2:  # 유사 문자열(오타 허용)
        for k in ("name", "name_en", "company", "company_en"):
            val = (v["fields"].get(k) or "").casefold()
            for w in [val] + val.split():
                if w and abs(len(w) - len(t)) <= 2 and SequenceMatcher(None, t, w).ratio() >= 0.75:
                    return True
    return False


def basic_search(db: Session, u: User, q: str = "", scope: str = "all", tag: str = "", org_id: int | None = None,
                 visibility: str = "", date_from: str = "", date_to: str = "", sort: str = "updated",
                 page: int = 1, size: int = 24) -> dict:
    rows = visible_rows(db, u)
    items = views(db, u, rows)
    if scope == "mine":
        items = [x for x in items if x["owned"]]
    elif scope == "shared":
        items = [x for x in items if not x["owned"]]
    elif scope == "favorites":
        items = [x for x in items if x["favorite"]]
    if tag:
        items = [x for x in items if tag in x["tags"]]
    if org_id:
        items = [x for x in items if x["organization_id"] == org_id]
    if visibility:
        items = [x for x in items if x["visibility"] == visibility]
    if date_from:
        items = [x for x in items if x["created_at"][:10] >= date_from]
    if date_to:
        items = [x for x in items if x["created_at"][:10] <= date_to]
    toks = [t for t in re.split(r"\s+", q.strip()) if t][:8]
    if toks:
        items = [x for x in items if all(match_token(t, x, haystack(x)) for t in toks)]
    keyf = {
        "name": lambda x: x["fields"].get("name", ""),
        "company": lambda x: (x["fields"].get("company") or x["fields"].get("company_en") or "~"),
        "created": lambda x: x["created_at"],
    }.get(sort)
    if keyf:
        items.sort(key=keyf, reverse=(sort == "created"))
    else:
        items.sort(key=lambda x: x["updated_at"], reverse=True)
    size = max(1, min(100, size))
    total = len(items)
    page = max(1, page)
    return {"total": total, "page": page, "size": size, "items": items[(page - 1) * size: page * size]}


# ---------------- AI 자연어 검색 ----------------
JOSA = re.compile(r"(으로|에서|에게|까지|부터|이랑|하고|와|과|을|를|이|가|은|는|의|에|도|로|만)$")
STOP = {"찾아줘", "찾아", "알려줘", "알려", "정리해줘", "정리", "보여줘", "관련", "분야", "관련된", "있는", "최근", "진행한", "진행",
        "담당자", "사람", "인물", "전문가", "기관", "외부", "협력기관", "협력업체", "업체", "명단", "목록", "누구", "어떤", "중", "및",
        "년간", "개월간", "동안", "업무협의를", "업무협의", "협의", "협의를", "변경된", "바뀐", "기반", "해줘", "줘", "좀", "내", "우리"}
SYNONYMS = {
    "ai": ["인공지능", "ai", "머신러닝", "딥러닝"], "인공지능": ["ai", "인공지능", "머신러닝"],
    "고장예측": ["고장예측", "예지정비", "예측정비", "pdm", "고장진단"], "예지정비": ["예지정비", "고장예측", "pdm"],
    "신재생에너지": ["신재생", "태양광", "풍력", "수소", "연료전지", "재생에너지"], "신재생": ["신재생", "태양광", "풍력", "수소", "재생에너지"],
    "데이터": ["데이터", "빅데이터", "data", "분석"], "발전설비": ["발전설비", "발전", "설비", "보일러", "터빈"],
    "풍력": ["풍력", "해상풍력"], "수소": ["수소", "연료전지", "h2"], "보안": ["보안", "사이버", "정보보호"],
}
CHANGE_WORDS = ("변경", "바뀐", "이직", "승진", "이동", "교체")
INTERACT_WORDS = ("협의", "미팅", "회의", "만난", "접촉", "면담", "협의를")


def parse_query(q: str) -> dict:
    days = None
    m = re.search(r"최근\s*(\d+)\s*(년|개월|달|주|일)", q)
    if m:
        n = int(m.group(1))
        days = n * {"년": 365, "개월": 30, "달": 30, "주": 7, "일": 1}[m.group(2)]
    elif "올해" in q:
        days = 366
    elif "최근" in q:
        days = 180
    words = []
    for w in re.split(r"[\s,.?!·/]+", q):
        w = w.strip()
        if not w:
            continue
        w2 = JOSA.sub("", w)
        if len(w2) >= 2 and w2 not in STOP and w not in STOP and not re.match(r"^\d+(년|개월|주|일|년간)?", w2):
            words.append(w2)
    expanded = {}
    for w in words:
        key = w.casefold()
        exp = set(SYNONYMS.get(key, [key]))
        for k, syn in SYNONYMS.items():
            if k in key and len(k) >= 2:
                exp.update(syn)
        expanded[w] = sorted(exp)
    return {"days": days, "keywords": words, "expanded": expanded,
            "want_changes": any(x in q for x in CHANGE_WORDS),
            "want_interactions": any(x in q for x in INTERACT_WORDS),
            "group_by_org": any(x in q for x in ("기관", "업체", "정리"))}


def nl_search(db: Session, u: User, q: str) -> dict:
    plan = parse_query(q)
    rows = visible_rows(db, u)
    vs = views(db, u, rows)
    by_id = {v["id"]: v for v in vs}
    since = utcnow() - timedelta(days=plan["days"]) if plan["days"] else None
    # 조회 가능한 접촉 이력: 내가 작성했거나(내 명함) 접촉 이력 공유가 허용된 명함의 SHARED 기록
    allowed_int = {c.id for c, _, _ in rows if c.owner_id == u.id or share_fields_of(c)["interactions"]}
    inter = {}
    if allowed_int:
        for it in db.scalars(select(Interaction).where(Interaction.contact_id.in_(allowed_int))):
            c_owner = next((c.owner_id for c, _, _ in rows if c.id == it.contact_id), None)
            if c_owner == u.id or it.visibility == "SHARED":
                inter.setdefault(it.contact_id, []).append(it)
    changes = {}
    own_ids = [c.id for c, _, _ in rows if c.owner_id == u.id]
    shared_ids = [c.id for c, _, _ in rows if c.owner_id != u.id]
    if plan["want_changes"]:
        for ch in db.scalars(select(ChangeHistory).where(ChangeHistory.contact_id.in_(own_ids + shared_ids))):
            v = by_id.get(ch.contact_id)
            if v and (ch.field in v["fields"]) and (not since or ch.created_at >= since):
                changes.setdefault(ch.contact_id, []).append(ch)
    results = []
    for v in vs:
        score, evidence = 0, []
        f = v["fields"]
        for w, exps in plan["expanded"].items():
            hit = False
            for k, val in list(f.items()) + [("tags", " ".join(v["tags"])), ("work_memo", v.get("work_memo", ""))]:
                low = (val or "").casefold()
                for e in exps:
                    if e and e in low:
                        weight = 3 if k in ("expertise", "tags") else 2 if k in ("department", "company", "title") else 1
                        score += weight
                        evidence.append({"type": "field", "field": k, "text": val[:120], "keyword": e})
                        hit = True
                        break
                if hit:
                    break
            for it in inter.get(v["id"], []):
                if since and it.met_on < since.strftime("%Y-%m-%d"):
                    continue
                blob = " ".join([it.content, it.project, it.kind, it.tags, it.follow_up]).casefold()
                for e in exps:
                    if e and e in blob:
                        score += 2
                        evidence.append({"type": "interaction", "date": it.met_on, "kind": it.kind,
                                         "text": (it.project + " · " + it.content)[:140], "keyword": e})
                        break
        if plan["want_interactions"] and inter.get(v["id"]) and not plan["keywords"]:
            recent = [it for it in inter[v["id"]] if not since or it.met_on >= since.strftime("%Y-%m-%d")]
            for it in recent[:2]:
                score += 1
                evidence.append({"type": "interaction", "date": it.met_on, "kind": it.kind, "text": it.content[:140]})
        if plan["want_changes"]:
            chs = changes.get(v["id"], [])
            if chs:
                score += 3
                for ch in chs[:3]:
                    evidence.append({"type": "change", "date": iso(ch.created_at), "field": ch.field,
                                     "text": f"{ch.old_value or '(없음)'} → {ch.new_value}"})
            elif not plan["keywords"]:
                continue
        if plan["want_interactions"] and plan["keywords"] and plan["days"]:
            if not any(e["type"] == "interaction" for e in evidence) and score < 3:
                continue
        if score > 0:
            results.append({"contact": v, "score": score, "evidence": evidence[:6]})
    results.sort(key=lambda r: -r["score"])
    results = results[:30]
    mode, summary = "rule", ""
    ai = None
    if llm.configured() and results:
        cands = [{"id": r["contact"]["id"], **{k: val for k, val in r["contact"]["fields"].items() if val},
                  "tags": r["contact"]["tags"], "evidence": [e["text"] for e in r["evidence"]]} for r in results]
        ai = llm.rank_people(q, cands)
    if ai:
        order = {x["id"]: i for i, x in enumerate(ai["results"])}
        reasons = {x["id"]: x["reason"] for x in ai["results"]}
        results = [dict(r, ai_reason=reasons[r["contact"]["id"]]) for r in results if r["contact"]["id"] in order]
        results.sort(key=lambda r: order[r["contact"]["id"]])
        mode, summary = "llm", ai["summary"]
    groups = []
    if plan["group_by_org"]:
        g = {}
        for r in results:
            name = r["contact"]["fields"].get("company") or r["contact"]["fields"].get("company_en") or "(기관 정보 없음)"
            g.setdefault(name, []).append(r["contact"]["id"])
        groups = [{"organization": k, "contact_ids": ids} for k, ids in g.items()]
    return {"query": q, "mode": mode, "llm": llm.status(), "plan": plan, "summary": summary,
            "results": results, "groups": groups}
