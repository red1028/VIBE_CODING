"""Local presentation components inspired by public-service information design."""
from datetime import date
from html import escape
from pathlib import Path

import streamlit as st


# Tab icons (Material Symbols font bundled inside Streamlit — works offline).
TAB_ICONS = {
    '한 장 요약': 'summarize', '내용 확인·수정': 'edit_note', '업무 길잡이': 'explore',
    '자료에 질문하기': 'forum', '출처 확인·파일 받기': 'download',
    '보관한 자료': 'inventory_2', '업무 일정': 'calendar_month', '알림·보고서': 'notifications', '마감 확인': 'alarm',
    '파일 찾기': 'search', '검색할 폴더 등록·갱신': 'create_new_folder',
}


def tab_labels(names):
    """Tab labels with a leading icon, so each tab's purpose is visible before reading."""
    return [f':material/{TAB_ICONS[name]}: {name}' if name in TAB_ICONS else name for name in names]


def defer_state(updates=None, pops=(), message=None):
    """Change state that belongs to widgets already drawn on this run (e.g. the draft editor):
    keep the change, rerun, and apply it before any widget is created."""
    st.session_state['_deferred_state'] = {'updates': dict(updates or {}), 'pops': list(pops), 'message': message}
    st.rerun()


def apply_deferred_state():
    deferred = st.session_state.pop('_deferred_state', None)
    if not deferred:
        return
    for key in deferred['pops']:
        st.session_state.pop(key, None)
    st.session_state.update(deferred['updates'])
    if deferred.get('message'):
        st.session_state['_deferred_message'] = deferred['message']


def korean_defaults():
    """Streamlit shows 'Choose an option' / 'Choose options' when nothing is chosen; say it in Korean."""
    if getattr(st, '_workbaton_korean', False):
        return
    for name, text in (('selectbox', '선택하세요'), ('multiselect', '하나 이상 선택하세요')):
        original = getattr(st, name)
        def wrapped(*args, _original=original, _text=text, **kwargs):
            kwargs.setdefault('placeholder', _text)
            return _original(*args, **kwargs)
        setattr(st, name, wrapped)
    st._workbaton_korean = True


def apply_theme():
    korean_defaults()
    css = Path(__file__).with_name('ui.css').read_text(encoding='utf-8')
    css += '\n' + Path(__file__).with_name('product.css').read_text(encoding='utf-8')
    st.markdown(f'<style>{css}</style>', unsafe_allow_html=True)


def sidebar_brand():
    st.markdown('''<div class="wb-sidebar-brand">
        <span class="wb-brand-mark" aria-hidden="true"><i></i><i></i></span>
        <div><strong>해빈살려</strong><span>업무 인수인계 도우미</span></div>
    </div><div class="wb-sidebar-description">공공업무 인수인계 워크스페이스</div>
    <div class="wb-nav-label">메뉴 <span></span></div>''', unsafe_allow_html=True)


def workspace_masthead():
    """Render before long operations, outside Streamlit's native toolbar."""
    st.markdown(f'''<div class="wb-masthead">
        <span><strong>해빈살려</strong><span class="wb-masthead-divider">·</span> 업무 인수인계 도우미</span>
        <span class="wb-environment"><time datetime="{date.today().isoformat()}" aria-label="오늘 날짜">{date.today():%Y.%m.%d}</time> <span class="wb-local-tag">이 PC에서만 작동</span></span>
    </div>''', unsafe_allow_html=True)


def active_model_label():
    """Display name of the model the built-in AI uses now (catalog label; a pinned file set by
    BRIDGE_LOCAL_MODEL shows its catalog label too), or None when it cannot be told."""
    try:
        import model_store
        path, key, label = model_store.active_model()
        if key == 'env' and path is not None:
            match = next((e for e in model_store.catalog().values() if e.get('filename') == Path(path).name), None)
            label = match['label'] if match else Path(path).stem
        return label
    except Exception:          # the badge must never break the page
        return None


def workspace_header(evidences, approved, knowledge_count, tasks, reports, ai_mode, show_overview=True, current_page=None, show_summary=True, local_ready=True):
    current_step = 3 if approved else 2 if evidences else 1
    steps = []
    for number, (title, description) in enumerate((
            ('자료 넣기', '문서 한 개부터 시작하세요'),
            ('내용 확인하기', '초안을 고치고 원문과 대조해요'),
            ('파일로 전달하기', '확인한 인수인계서를 내려받아요')), 1):
        status = 'done' if number < current_step else 'current' if number == current_step else 'waiting'
        current = ' aria-current="step"' if status == 'current' else ''
        steps.append(f'<li class="wb-step {status}"{current}><span class="wb-step-number">{number:02}</span>'
                     f'<div><strong>{title}</strong><span>{description}</span></div></li>')
    mode_label = {'회사 AI API': '기관 AI 사용', '내장 로컬 AI': 'AI 준비 · 인터넷 없이 작동'}.get(ai_mode, '문서 검색만 사용')
    badge_class = 'wb-mode-badge'
    if ai_mode == '내장 로컬 AI' and not local_ready:      # never claim the built-in AI is ready without a model
        mode_label, badge_class = 'AI 모델 준비 필요 · 문서 기능은 사용 가능', 'wb-mode-badge wb-mode-badge-pending'
    elif ai_mode == '내장 로컬 AI':
        model_name = active_model_label()
        if model_name:                                    # which model answers now, e.g. 'Gemma 4 E2B'
            mode_label = f'AI 준비 · {escape(model_name)} · 인터넷 없이 작동'
    title, description = {
        '처음 오셨나요?': ('업무 인수인계', '흩어진 자료를 연결하고, 다음 담당자에게 업무의 맥락을 전합니다.'),
        '자료 가져오기': ('① 자료 넣기', '문서를 안전하게 읽고, 출처가 연결된 인수인계 초안을 준비합니다.'),
        '인수인계서 확인': ('② 인수인계서 확인·전달', '원문을 대조하고 내용을 다듬어, 신뢰할 수 있는 인수인계서를 완성합니다.'),
        '일정·보고서': ('업무 일정과 보고서', '보관한 자료를 바탕으로 마감 일정과 검토할 보고서를 관리합니다.'),
        '내 PC 파일 찾기': ('내 PC 파일 찾기', '등록한 폴더의 파일명과 본문에서 필요한 자료를 찾습니다.'),
    }.get(current_page, ('업무 인수인계', '자료에서 근거를 찾고, 업무의 맥락을 이어갑니다.'))
    st.markdown(f'''<div class="wb-page-heading"><div>
        <h1>{escape(title)}</h1><p class="wb-lead">{escape(description)}</p></div>
        <span class="{badge_class}"><span aria-hidden="true"></span>{mode_label}</span>
    </div>''', unsafe_allow_html=True)
    if not show_overview:
        return
    st.markdown(f'<ol class="wb-steps" aria-label="현재 세션 인수인계 진행 단계">{"".join(steps)}</ol>', unsafe_allow_html=True)
    if not show_summary:
        return
    status = '확인 완료' if approved else '검토 중' if evidences else '자료 등록 전'
    metrics = (
        ('보관한 자료 내용', f'{knowledge_count:,}', '건', '이 PC에 저장된 검색용 내용'),
        ('진행 중인 업무', f'{sum(t["status"] == "pending" for t in tasks):,}', '건', '등록한 업무 일정 기준'),
        ('검토 대기 보고서', f'{sum(r["status"] == "draft" for r in reports):,}', '건', '담당자 검토가 필요한 초안'),
        ('현재 인수인계서', status, '', '저장 버튼으로 이 PC에 보관'),
    )
    cards = ''.join(f'<div class="wb-summary-card"><span class="wb-summary-label">{escape(label)}</span>'
                    f'<div class="wb-summary-value">{escape(value)}<small>{unit}</small></div>'
                    f'<span class="wb-summary-detail">{escape(detail)}</span></div>'
                    for label, value, unit, detail in metrics)
    st.markdown(f'<div class="wb-summary" aria-label="업무 현황">{cards}</div>', unsafe_allow_html=True)


def welcome():
    st.markdown('''<div class="wb-welcome">
        <div class="wb-hero-copy"><span class="wb-hero-kicker">연속성 있는 행정, 연결되는 업무</span>
        <h2>담당자는 바뀌어도,<br>업무의 맥락은 이어지도록.</h2>
        <p>문서를 읽고, 근거를 연결하고, 인수인계서로 정리합니다.<br>
        다음 담당자의 첫 업무를 더 명확하게 시작하세요.</p>
        <div class="wb-hero-tags"><span>출처 기반 초안</span><span>담당자 검토</span><span>내 PC에서 처리</span></div></div>
        <div class="wb-hero-art" role="img" aria-label="업무자료에서 출처가 연결된 인수인계서를 만드는 흐름 예시">
        <div class="wb-source-stack"><span class="wb-art-label">업무자료</span><div>HWP <i></i></div><div>PDF <i></i></div><div>XLSX <i></i></div></div>
        <span class="wb-art-connector" aria-hidden="true">→</span>
        <div class="wb-document-preview"><div class="wb-document-top"><span>해빈살려</span><span>초안</span></div>
        <strong>업무 인수인계서</strong><span class="wb-document-subtitle">근거를 연결한 업무의 다음 장</span>
        <div class="wb-document-row"><b>01</b><span>업무 개요</span><i></i></div>
        <div class="wb-document-row"><b>02</b><span>주요 일정</span><i></i></div>
        <div class="wb-document-row"><b>03</b><span>현안 및 처리 절차</span><i></i></div>
        <div class="wb-document-bottom"><span aria-hidden="true">✓</span> 원문 출처와 함께 확인</div></div>
        <span class="wb-art-caption">인수인계 흐름 예시</span></div>
    </div><div class="wb-home-section"><div><span>시작하기</span><h3>오늘의 업무, 여기서 시작하세요</h3></div>
    <p>자료 등록부터 검토와 전달까지, 단계별로 이어집니다.</p></div>''', unsafe_allow_html=True)


def section_heading(number, title, description):
    st.markdown(f'<div class="wb-section-heading"><span class="wb-section-number">{escape(number)}</span>'
                f'<div><h2>{escape(title)}</h2><p>{escape(description)}</p></div></div>', unsafe_allow_html=True)


def footer():
    st.markdown('<footer class="wb-footer"><strong>해빈살려</strong>'
                '<span>근거로 연결하는 업무의 연속성</span><span>이 PC에서 작동 · 담당자 검토 후 활용</span></footer>', unsafe_allow_html=True)
