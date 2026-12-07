"""OCR 줄 → 명함 구조화 데이터 (규칙 기반). 모든 값은 OCR 원문 줄의 부분 문자열이며 근거(줄 번호·신뢰도)를 함께 반환한다."""
from __future__ import annotations

import re

HANGUL = re.compile(r"[가-힣]")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
PHONE = re.compile(r"\+82[\s.-]?(?:\(0\))?\s?0?\d{1,2}[\s.-]?\d{3,4}[\s.-]?\d{4}|\(?0\d{1,2}\)?[\s.)-]?\d{3,4}[\s.-]?\d{4}")
STRONG_ORG_END = ("재단", "공사", "공단", "협회", "진흥원", "평가원", "연구원", "연구소", "대학교", "(주)", "㈜", "주식회사", "조합", "학회")
URL = re.compile(r"(?:https?://)?(?:www\.)[A-Za-z0-9.-]+\.[A-Za-z]{2,}(?:/[^\s]*)?|https?://[^\s]+")
POSTAL = re.compile(r"(?:\(우\)|우편번호|우\s|\[|\()?\s*\b(\d{5})\b")

MOBILE_LABEL = re.compile(r"(?:^|[\s|/·,])(M|Mobile|Mob|HP|H\.P|C|Cell|휴대폰|휴대전화|핸드폰|모바일)\s*[.:)]?\s*$", re.I)
PHONE_LABEL = re.compile(r"(?:^|[\s|/·,])(T|Tel|Phone|O|Office|D|Direct|전화|직통|사무실)\s*[.:)]?\s*$", re.I)
FAX_LABEL = re.compile(r"(?:^|[\s|/·,])(F|Fax|팩스|FAX)\s*[.:)]?\s*$", re.I)

POSITIONS_KO = ["대표이사", "부사장", "사장", "회장", "전무", "상무", "이사", "본부장", "센터장", "처장", "실장", "팀장", "소장", "원장",
                "단장", "부장", "차장", "과장", "대리", "주임", "사원", "수석연구원", "책임연구원", "선임연구원", "전임연구원",
                "주임연구원", "연구원", "전문위원", "위원", "교수", "부교수", "조교수", "매니저", "컨설턴트", "엔지니어", "수석", "책임",
                "선임", "프로", "대표", "파트장", "그룹장", "책임매니저", "선임매니저"]
TITLES_KO = {"본부장", "센터장", "처장", "실장", "팀장", "소장", "원장", "단장", "파트장", "그룹장"}
POSITIONS_EN = ["Chief Executive Officer", "Vice President", "Senior Vice President", "President", "CEO", "CTO", "CFO", "COO",
                "Executive Director", "Managing Director", "Director", "Senior Manager", "General Manager", "Manager",
                "Principal Researcher", "Senior Researcher", "Research Fellow", "Researcher", "Principal Engineer",
                "Senior Engineer", "Engineer", "Professor", "Consultant", "Specialist", "Officer", "Team Lead", "Head of",
                "Associate", "Analyst", "Partner"]
ORG_KO = ["주식회사", "(주)", "㈜", "공사", "공단", "재단", "연구소", "협회", "대학교", "학교", "그룹", "발전", "에너지", "기술",
          "산업", "전력", "엔지니어링", "솔루션", "시스템", "건설", "중공업", "테크", "청", "기관", "진흥원", "평가원", "연구원", "조합",
          "컨설팅", "코리아", "랩스", "파트너스"]
ORG_EN = ["Inc", "Co.", "Ltd", "Corp", "Corporation", "Company", "Institute", "University", "Foundation", "Association",
          "Group", "Solutions", "Energy", "Technologies", "Technology", "Systems", "Engineering", "Power", "Agency", "Labs",
          "Partners", "Industries", "Council", "Center", "Centre"]
DEPT_SUFFIX_KO = re.compile(r"[가-힣A-Za-z0-9]+(?:사업부|사업단|사업본부|본부|부문|센터|연구소|연구실|팀|실|처|부|과|단|그룹|파트|국)$")
DEPT_EN = re.compile(r"\b(Department|Dept\.?|Team|Division|Office|Unit|Bureau|Group|Lab|Development|Planning|Sales|Marketing|Operations|Strategy|Cooperation|Affairs|Relations)\b", re.I)
ADDR_KO = re.compile(r"(특별시|광역시|특별자치|[가-힣]+도\s|[가-힣]+시\s|[가-힣]+구\s|[가-힣]+군\s|[가-힣0-9]+로\s?\d|[가-힣0-9]+길\s?\d|[가-힣]+읍|[가-힣]+면\s)")
ADDR_EN = re.compile(r"\b(Seoul|Busan|Incheon|Daejeon|Daegu|Gwangju|Ulsan|Sejong|Korea|Gyeonggi|-ro|-gil|Road|Street|St\.|Avenue|Ave\.|Floor|Suite|Bldg)\b", re.I)
LABELS = {
    "name": r"(?:이름|성명|Name)", "company": r"(?:회사|기관|회사명|Company)", "department": r"(?:부서|소속|Department|Dept)",
    "position": r"(?:직급|직위|Title|Position)", "title": r"(?:직책)", "address": r"(?:주소|Address|Addr)",
    "expertise": r"(?:전문분야|전문 분야|분야|자격|Expertise|Specialty|Field)",
}
SPLIT = re.compile(r"\s*[|·•/,]\s*|\s{2,}")


def norm_phone(s: str) -> str:
    d = re.sub(r"\D", "", s or "")
    if d.startswith("82"):
        d = "0" + d[2:].lstrip("0")
    return d


def is_mobile_number(s: str) -> bool:
    return bool(re.match(r"01[016789]\d{7,8}$", norm_phone(s)))


def clean_label(text: str) -> str:
    return re.sub(r"^\s*(?:" + "|".join(LABELS.values()) + r")\s*[:：.]?\s*", "", text, flags=re.I).strip()


def _has_org_kw(seg: str) -> bool:
    if HANGUL.search(seg):
        if any(p in seg for p in ("책임연구원", "선임연구원", "수석연구원", "전임연구원", "주임연구원")) or seg.strip() == "연구원":
            return any(k in seg for k in ORG_KO if k != "연구원") and not DEPT_SUFFIX_KO.search(seg)
        return any(k in seg for k in ORG_KO)
    return any(re.search(r"\b" + re.escape(k).replace(r"\.", r"\.?"), seg, re.I) for k in ORG_EN)


def _position_in(seg: str) -> tuple[str, str]:
    """세그먼트에서 (직급, 직책) 탐지"""
    pos, title = "", ""
    s = seg.strip()
    if HANGUL.search(s):
        for p in sorted(POSITIONS_KO, key=len, reverse=True):
            if s.endswith(p) or s == p or re.search(r"(?:^|\s)" + p + r"(?:$|\s)", s):
                if p in TITLES_KO:
                    title = title or p
                else:
                    pos = pos or p
        return pos, title
    for p in POSITIONS_EN:
        m = re.search(r"\b" + re.escape(p) + r"\b.*$" if p == "Head of" else r"\b" + re.escape(p) + r"\b", s, re.I)
        if m:
            return s if len(s) <= 60 else m.group(0), ""
    return "", ""


def _kor_name(seg: str) -> str | None:
    s = seg.strip()
    compact = re.sub(r"\s+", "", s)
    if re.fullmatch(r"[가-힣]{2,4}", compact) and (s == compact or re.fullmatch(r"(?:[가-힣]\s){1,3}[가-힣]", s)):
        if compact in POSITIONS_KO or any(compact.endswith(x) for x in ("팀", "부", "실", "처", "과", "센터", "본부")):
            return None
        if _has_org_kw(compact):
            return None
        return compact
    return None


def _eng_name(seg: str) -> str | None:
    s = seg.strip()
    if re.fullmatch(r"(?:[A-Z][a-zA-Z'\-]+|[A-Z]{2,})(?:\s(?:[A-Z][a-zA-Z'\-]+|[A-Z]{2,}|[A-Z]\.)){1,3}", s):
        if _has_org_kw(s) or _position_in(s)[0] or DEPT_EN.search(s) or ADDR_EN.search(s):
            return None
        return s
    return None


def extract(lines: list[dict]) -> tuple[dict, dict]:
    """lines: [{"text","confidence",("box")}] → (fields, evidence)"""
    info: dict[str, str] = {}
    ev: dict[str, dict] = {}

    def put(field, value, i, method="rule"):
        value = (value or "").strip(" :：,|·")
        if value and field not in info:
            info[field] = value
            ln = lines[i]
            ev[field] = {"line": i, "source": ln["text"], "confidence": ln.get("confidence"), "method": method}

    texts = [str(x["text"]) for x in lines]
    used: set[int] = set()

    # 1) 라벨 기반 ("이름: 홍길동")
    for i, t in enumerate(texts):
        for f, lab in LABELS.items():
            m = re.match(r"^\s*" + lab + r"\s*[:：]\s*(.+)$", t, re.I)
            if m:
                put(f, m.group(1), i)
                used.add(i)

    # 2) 이메일 / 홈페이지 / 전화
    for i, t in enumerate(texts):
        for m in EMAIL.finditer(t):
            put("email", m.group(0), i)
            used.add(i)
        tt = EMAIL.sub(" ", t)
        m = URL.search(tt)
        if m:
            put("website", m.group(0), i)
            used.add(i)
        for m in PHONE.finditer(tt):
            num = m.group(0).strip()
            before = tt[:m.start()]
            if MOBILE_LABEL.search(before):
                put("mobile", num, i)
            elif FAX_LABEL.search(before):
                put("fax", num, i)
            elif PHONE_LABEL.search(before):
                put("phone", num, i)
            elif is_mobile_number(num):
                put("mobile", num, i)
            elif "phone" not in info:
                put("phone", num, i)
            else:
                put("fax", num, i) if re.search(r"fax|팩스|F\.", t, re.I) else None
            used.add(i)

    # 3) 주소·우편번호
    for i, t in enumerate(texts):
        if i in used and "address" in info:
            continue
        body = clean_label(t)
        if (ADDR_KO.search(body + " ") and HANGUL.search(body)) or (len(ADDR_EN.findall(body)) >= 2 and re.search(r"\d", body)):
            if EMAIL.search(body) or (PHONE.search(body) and not re.search(r"(로|길)\s?\d", body)):
                continue
            m = POSTAL.search(body)
            if m:
                put("postal_code", m.group(1), i)
                body = (body[:m.start()] + body[m.end():]).strip(" ()[]")
            put("address", re.sub(r"^\(?우\)?\s*", "", body), i)
            used.add(i)
    for i, t in enumerate(texts):
        if "postal_code" not in info:
            m = re.search(r"(?:\(우\)|우편번호|우\.)\s*(\d{5})", t)
            if m:
                put("postal_code", m.group(1), i)

    # 4) 회사·부서·직급·이름 (세그먼트 단위)
    name_cands: list[tuple[float, int, str]] = []
    for i, t in enumerate(texts):
        if i in used:
            continue
        segs = [s for s in SPLIT.split(t) if s and s.strip()]
        for seg in segs:
            seg = seg.strip()
            pos, title = _position_in(seg)
            kn = _kor_name(seg)
            if kn:
                h = 0.0
                box = lines[i].get("box")
                if box:
                    h = max(p[1] for p in box) - min(p[1] for p in box)
                name_cands.append((h, i, kn))
                continue
            strong = HANGUL.search(seg) and seg.strip().endswith(STRONG_ORG_END) and not (pos or title)
            if strong or (_has_org_kw(seg) and not DEPT_SUFFIX_KO.search(seg.replace("(주)", "").replace("㈜", ""))) or (
                    _has_org_kw(seg) and any(k in seg for k in ("(주)", "㈜", "주식회사"))):
                if HANGUL.search(seg):
                    put("company", seg, i)
                else:
                    put("company_en", seg, i)
                continue
            if HANGUL.search(seg) and (DEPT_SUFFIX_KO.search(seg) and not (pos or title) or
                                       (pos or title) and DEPT_SUFFIX_KO.search(seg.split()[0] if seg.split() else "")):
                parts = seg.split()
                dept = parts[0] if (pos or title) and len(parts) > 1 else seg
                if dept not in POSITIONS_KO:
                    put("department", dept, i)
                    if dept == seg:
                        continue
            elif not HANGUL.search(seg) and DEPT_EN.search(seg) and not pos:
                put("department", seg, i)
                continue
            if pos:
                put("position", pos if HANGUL.search(seg) else seg, i)
            if title:
                put("title", title, i)
            if not (pos or title):
                en = _eng_name(seg)
                if en:
                    name_cands.append((-1.0, i, en))
    kor = [c for c in name_cands if HANGUL.search(c[2])]
    eng = [c for c in name_cands if not HANGUL.search(c[2])]
    if kor:
        best = max(kor, key=lambda c: (c[0], -c[1]))
        put("name", best[2], best[1])
    if eng:
        put("name_en", eng[0][2], eng[0][1])
        if "name" not in info:
            put("name", eng[0][2], eng[0][1])
    if "company" not in info and "company_en" in info:
        pass
    return info, ev
