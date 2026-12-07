import { h, api, state, toast, button, dialog, confirmDlg, fmt, pageHead, empty } from './core.js';

const MB = (b) => (b / 1048576).toFixed(1) + ' MB';
const GB = (b) => (b / 1073741824).toFixed(1) + ' GB';

export async function adminPage(el, params = {}) {
  if (state.me.role !== 'ADMIN') { el.replaceChildren(empty('관리자 권한이 필요합니다')); return; }
  const tabs = [['status', '운영 상태'], ['users', '사용자'], ['depts', '부서'], ['sessions', '세션'], ['audit', '감사로그'], ['settings', '시스템 설정·보존기간']];
  const tab = params.tab || 'status';
  const body = h('div');
  el.replaceChildren(pageHead('관리자', '사용자·운영·보안 관리 화면입니다. 관리자 권한에는 다른 임직원의 비공개 명함 열람 권한이 포함되지 않습니다.'),
    h('div', { class: 'tabs', role: 'tablist' }, tabs.map(([k, l]) => h('button', { role: 'tab', type: 'button', 'aria-selected': String(k === tab), onclick: () => { location.hash = '#/admin?tab=' + k; } }, l))), body);
  await ({ status, users, depts, sessions, audit, settings }[tab])(body);
}

async function status(el) {
  const s = await api('/admin/status');
  const ok = (b, t) => h('span', { class: 'badge ' + (b ? 'green' : 'red') }, t);
  el.replaceChildren(h('div', { class: 'grid g3' },
    h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '서버')), h('div', { class: 'panel-b' }, h('dl', { class: 'kv' },
      h('dt', null, '버전'), h('dd', null, s.version), h('dt', null, '모드'), h('dd', null, s.mode === 'demo' ? 'DEMO' : 'ENTERPRISE'), h('dt', null, '가동 시간'), h('dd', null, `${Math.floor(s.uptime_s / 60)}분`),
      h('dt', null, '인증 방식'), h('dd', null, s.auth_mode === 'header' ? 'SSO 연계(신뢰 프록시 헤더)' : '로컬 계정')))),
    h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '데이터베이스')), h('div', { class: 'panel-b' }, h('dl', { class: 'kv' },
      h('dt', null, '상태'), h('dd', null, ok(s.database.ok, s.database.ok ? '정상' : '오류')), h('dt', null, '종류'), h('dd', null, s.database.dialect), h('dt', null, '응답'), h('dd', null, `${s.database.latency_ms}ms`)))),
    h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '저장공간')), h('div', { class: 'panel-b' }, h('dl', { class: 'kv' },
      h('dt', null, '명함 이미지'), h('dd', null, MB(s.storage.images_bytes)), h('dt', null, '데이터 전체'), h('dd', null, MB(s.storage.data_bytes)),
      h('dt', null, '디스크 여유'), h('dd', null, `${GB(s.storage.disk_free_bytes)} / ${GB(s.storage.disk_total_bytes)}`)))),
    h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, 'OCR 서비스')), h('div', { class: 'panel-b stack' },
      ...s.ocr.engines.map(e => h('div', { class: 'row between' }, h('span', null, e.name), ok(e.available, e.available ? '사용 가능' : '사용 불가'))),
      h('p', { class: 'small muted' }, `최근 30일 처리: 성공 ${s.ocr.jobs_30d.DONE || 0} · 실패 ${s.ocr.jobs_30d.FAILED || 0} · 평균 ${s.ocr.avg_ms}ms`),
      s.ocr.recent_errors.length ? h('ul', { class: 'small' }, s.ocr.recent_errors.map(e => h('li', null, `${fmt(e.created_at)} ${e.engine}: ${e.error}`))) : null)),
    h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '내부 LLM')), h('div', { class: 'panel-b' }, h('dl', { class: 'kv' },
      h('dt', null, '상태'), h('dd', null, ok(s.llm.state === 'OK', s.llm.state)), h('dt', null, '설명'), h('dd', null, s.llm.detail)))),
    h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '통계')), h('div', { class: 'panel-b' }, h('dl', { class: 'kv' },
      h('dt', null, '사용자'), h('dd', null, `${s.counts.active_users} / ${s.counts.users} (활성/전체)`), h('dt', null, '명함'), h('dd', null, s.counts.contacts),
      h('dt', null, '이미지'), h('dd', null, s.counts.images), h('dt', null, '24시간 실패·거부'), h('dd', null, s.counts.audit_failures_24h))))),
    h('p', { class: 'small muted mt' }, 'Prometheus 지표: /metrics (서버 로컬 또는 METRICS_TOKEN 보유자만 접근)'));
}

async function users(el) {
  const [list, deps] = await Promise.all([api('/admin/users'), api('/admin/departments')]);
  const add = button('사용자 등록', () => userDialog(deps, null, () => users(el)), { cls: 'primary' });
  el.replaceChildren(h('div', { class: 'row end' }, add), h('section', { class: 'panel mt' }, h('div', { class: 'tbl-wrap' }, h('table', { class: 'tbl' },
    h('thead', null, h('tr', null, ['아이디', '이름', '부서', '역할', '상태', '최근 로그인', '관리'].map(x => h('th', null, x)))),
    h('tbody', null, list.map(u => h('tr', null, h('td', null, u.username), h('td', null, u.display_name), h('td', null, u.department), h('td', null, u.role === 'ADMIN' ? '관리자' : '사용자'),
      h('td', null, u.is_active ? h('span', { class: 'badge green' }, '활성') : h('span', { class: 'badge red' }, '비활성'), u.locked ? h('span', { class: 'badge amber' }, '잠김') : null),
      h('td', null, fmt(u.last_login_at)),
      h('td', null, h('div', { class: 'row' }, button('수정', () => userDialog(deps, u, () => users(el)), { cls: 'sm' }),
        button(u.is_active ? '비활성화' : '활성화', async () => { if (!u.is_active || await confirmDlg('계정 비활성화', `${u.display_name} 계정을 비활성화하면 즉시 로그아웃되고 접근이 차단됩니다. 공유된 명함은 조직 자산으로 유지됩니다.`, { okLabel: '비활성화', danger: true })) { await api('/admin/users/' + u.id, { method: 'PUT', body: { is_active: !u.is_active } }); users(el); } }, { cls: 'sm' }),
        button('비밀번호 초기화', async () => { if (!await confirmDlg('비밀번호 초기화', `${u.display_name}의 비밀번호를 임시 비밀번호로 초기화하고 모든 세션을 종료합니다.`)) return; const r = await api(`/admin/users/${u.id}/reset-password`, { method: 'POST' }); dialog('임시 비밀번호', h('div', { class: 'stack' }, h('p', null, r.note), h('code', { class: 'badge' }, r.temporary_password))); }, { cls: 'sm' }),
        u.locked ? button('잠금 해제', async () => { await api(`/admin/users/${u.id}/unlock`, { method: 'POST' }); users(el); }, { cls: 'sm' }) : null)))))))));
}
function userDialog(deps, u, done) {
  const username = h('input', { value: u?.username || '', disabled: !!u, pattern: '[A-Za-z0-9_.-]{3,50}' });
  const name = h('input', { value: u?.display_name || '' });
  const dep = h('select', null, deps.map(d => h('option', { value: d.id, selected: u?.department_id === d.id }, d.name)));
  const role = h('select', null, h('option', { value: 'USER', selected: u?.role === 'USER' }, '사용자'), h('option', { value: 'ADMIN', selected: u?.role === 'ADMIN' }, '관리자'));
  const pw = h('input', { type: 'password', autocomplete: 'new-password' });
  const save = button('저장', async () => {
    if (u) await api('/admin/users/' + u.id, { method: 'PUT', body: { display_name: name.value, department_id: +dep.value, role: role.value } });
    else await api('/admin/users', { method: 'POST', body: { username: username.value, display_name: name.value, department_id: +dep.value, role: role.value, password: pw.value } });
    d.close(); toast(u ? '수정되었습니다. 부서 변경 시 공유 권한이 즉시 재평가됩니다' : '등록되었습니다(최초 로그인 시 비밀번호 변경 필요)', 'ok'); done();
  }, { cls: 'primary' });
  const d = dialog(u ? '사용자 수정' : '사용자 등록', h('div', { class: 'form-grid' }, h('label', { class: 'field' }, '아이디', username), h('label', { class: 'field' }, '이름', name),
    h('label', { class: 'field' }, '부서', dep), h('label', { class: 'field' }, '역할', role), u ? null : h('label', { class: 'field full' }, '초기 비밀번호 (10자 이상, 영문·숫자·특수문자)', pw)), { actions: [button('취소', () => d.close()), save] });
}

async function depts(el) {
  const list = await api('/admin/departments');
  const code = h('input', { placeholder: '부서 코드 (예: RND)', 'aria-label': '부서 코드' }), name = h('input', { placeholder: '부서명', 'aria-label': '부서명' });
  el.replaceChildren(h('section', { class: 'panel' }, h('div', { class: 'panel-b row' }, code, name, button('부서 추가', async () => { await api('/admin/departments', { method: 'POST', body: { code: code.value, name: name.value } }); depts(el); }, { cls: 'primary', ok: '추가되었습니다' }))),
    h('section', { class: 'panel mt' }, h('table', { class: 'tbl' }, h('thead', null, h('tr', null, ['코드', '부서명', '사용자 수', ''].map(x => h('th', null, x)))),
      h('tbody', null, list.map(d => { const n = h('input', { value: d.name, 'aria-label': '부서명' }); return h('tr', null, h('td', null, d.code), h('td', null, n), h('td', null, d.users),
        h('td', null, button('이름 저장', async () => { await api('/admin/departments/' + d.id, { method: 'PUT', body: { code: d.code, name: n.value } }); }, { cls: 'sm', ok: '저장되었습니다' }))); })))));
}

async function sessions(el) {
  const list = await api('/admin/sessions');
  el.replaceChildren(h('section', { class: 'panel' }, list.length ? h('div', { class: 'tbl-wrap' }, h('table', { class: 'tbl' },
    h('thead', null, h('tr', null, ['사용자', '로그인', '최근 활동', '만료', 'IP', '브라우저', ''].map(x => h('th', null, x)))),
    h('tbody', null, list.map(s => h('tr', null, h('td', null, s.user), h('td', null, fmt(s.created_at)), h('td', null, fmt(s.last_seen_at)), h('td', null, fmt(s.expires_at)), h('td', null, s.ip), h('td', { class: 'small' }, s.user_agent),
      h('td', null, button('해당 사용자 전체 로그아웃', async () => { const r = await api('/admin/sessions/revoke-user/' + s.user_id, { method: 'POST' }); toast(`${r.revoked}개 세션 종료`, 'ok'); sessions(el); }, { cls: 'sm danger' }))))))) : empty('활성 세션이 없습니다')));
}

async function audit(el, page = 1, action = '') {
  const r = await api('/admin/audit', { query: { page, size: 50, action } });
  const sel = h('select', { 'aria-label': '이벤트 필터' }, h('option', { value: '' }, '전체 이벤트'), r.actions.map(a => h('option', { value: a, selected: a === action }, a)));
  sel.addEventListener('change', () => audit(el, 1, sel.value));
  const pages = Math.ceil(r.total / 50);
  el.replaceChildren(h('div', { class: 'toolbar' }, sel, h('span', { class: 'small muted' }, `총 ${r.total}건 · 비밀번호·토큰·명함 내용은 기록하지 않습니다`)),
    h('section', { class: 'panel' }, h('div', { class: 'tbl-wrap' }, h('table', { class: 'tbl' },
      h('thead', null, h('tr', null, ['일시', '사용자', '이벤트', '대상', '결과', 'IP', '상세'].map(x => h('th', null, x)))),
      h('tbody', null, r.items.map(x => h('tr', null, h('td', null, fmt(x.created_at)), h('td', null, x.actor), h('td', null, h('code', null, x.action)), h('td', { class: 'small' }, `${x.target_type} ${x.target_id.slice(0, 8)}`),
        h('td', null, h('span', { class: 'badge ' + (x.result === 'OK' ? 'green' : 'red') }, x.result)), h('td', null, x.ip), h('td', { class: 'small' }, x.detail))))))),
    pages > 1 ? h('div', { class: 'pager' }, button('이전', () => audit(el, Math.max(1, page - 1), action), { cls: 'sm' }), h('span', { class: 'small' }, `${page}/${pages}`), button('다음', () => audit(el, Math.min(pages, page + 1), action), { cls: 'sm' })) : null);
}

async function settings(el) {
  const [s, ret] = await Promise.all([api('/admin/settings'), api('/admin/retention')]);
  const org = h('input', { type: 'checkbox', checked: s.allow_org_share });
  const orgName = h('input', { value: s.org_name, 'aria-label': '기관명' });
  const color = h('input', { type: 'color', value: s.brand_color, 'aria-label': '브랜드 색상' });
  const labels = { AUDIT_LOG: '감사로그', OCR_RAW: 'OCR 원문(인식 텍스트)', NOTIFICATION: '알림' };
  el.replaceChildren(h('div', { class: 'grid g2' },
    h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '공유 정책·기관 설정')), h('div', { class: 'panel-b stack' },
      h('label', { class: 'check' }, org, '전사 공유 허용 (기관 개인정보 처리 근거·정책 확인 후 활성화)'),
      h('p', { class: 'small muted' }, '비활성화하면 기존 전사 공유 명함도 즉시 다른 사용자에게 보이지 않습니다.'),
      h('label', { class: 'field' }, '기관명', orgName), h('label', { class: 'field' }, '브랜드 색상', color),
      h('div', { class: 'row end' }, button('저장', async () => { await api('/admin/settings', { method: 'PUT', body: { allow_org_share: org.checked, org_name: orgName.value, brand_color: color.value } }); state.me.org_share_allowed = org.checked; }, { cls: 'primary', ok: '저장되었습니다' })),
      h('dl', { class: 'kv small' }, h('dt', null, '세션'), h('dd', null, `최대 ${s.session_hours}시간 · 미사용 ${s.session_idle_minutes}분 만료`), h('dt', null, '로그인 제한'), h('dd', null, `${s.login_max_failures}회 실패 시 잠금`),
        h('dt', null, '업로드'), h('dd', null, `파일당 ${s.max_upload_mb}MB`), h('dt', null, 'OCR 엔진'), h('dd', null, s.ocr_engine)),
      h('p', { class: 'small muted' }, '세션·업로드·인증 방식은 서버 환경변수로 관리합니다(.env).'))),
    h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '보유기간·파기')), h('div', { class: 'panel-b stack' },
      ...ret.map(r => { const days = h('input', { type: 'number', min: 1, max: 3650, value: r.days, 'aria-label': labels[r.target] + ' 보유일수' }); const en = h('input', { type: 'checkbox', checked: r.enabled });
        return h('div', { class: 'row between' }, h('span', null, h('b', null, labels[r.target]), h('div', { class: 'small muted' }, `최근 실행 ${fmt(r.last_run_at)}`)),
          h('div', { class: 'row' }, days, h('label', { class: 'check' }, en, '사용'), button('저장', async () => { await api('/admin/retention/' + r.target, { method: 'PUT', body: { days: +days.value, enabled: en.checked } }); }, { cls: 'sm', ok: '저장되었습니다' }))); }),
      h('div', { class: 'row end' }, button('보유기간 경과 데이터 지금 파기', async () => { const r = await api('/admin/retention/run', { method: 'POST' }); toast('파기 완료: ' + Object.entries(r.purged).map(([k, v]) => `${labels[k]} ${v}건`).join(', '), 'ok'); settings(el); }, { cls: 'danger' })),
      h('p', { class: 'small muted' }, '명함 자체는 소유자가 삭제하면 이미지 파일까지 즉시 파기됩니다. 백업본은 scripts/backup.py 정책에 따라 별도 보관·파기합니다.'))),
    state.me.mode === 'demo' ? h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '데모 데이터 초기화')), h('div', { class: 'panel-b stack' },
      h('p', { class: 'small' }, 'DEMO MODE 전용. 모든 데이터·이미지를 지우고 가상 사용자·부서·명함으로 되돌립니다.'),
      h('div', { class: 'row end' }, button('데모 데이터 초기화', async () => { if (!await confirmDlg('데모 초기화', '모든 데이터가 초기 시연 상태로 돌아갑니다. 계속할까요?', { okLabel: '초기화', danger: true })) return; await api('/admin/demo/reset', { method: 'POST' }); toast('초기화되었습니다. 다시 로그인하세요', 'ok'); setTimeout(() => location.reload(), 800); }, { cls: 'danger solid' })))) : null));
}
