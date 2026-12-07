import { h, s, icon, api, state, toast, button, dialog, confirmDlg, fmt, fmtD, visBadge, VIS, empty, pageHead, go, debounce, initials } from './core.js';

// ---------------- 공통 렌더러 ----------------
export function orgLine(f) { return [f.company || f.company_en, f.department, [f.position, f.title].filter(Boolean).join(' / ')].filter(Boolean).join(' · '); }
export function cardTile(v) {
  const f = v.fields;
  return h('button', { class: 'panel bcard', type: 'button', onclick: () => go('#/card/' + v.id), 'aria-label': `${f.name} 명함 상세 보기` },
    v.favorite ? h('span', { class: 'star', title: '즐겨찾기' }, icon('star')) : null,
    h('div', { class: 'nm' }, f.name, f.name_en && f.name_en !== f.name ? h('small', null, f.name_en) : null),
    h('div', { class: 'org' }, orgLine(f) || '소속 정보 없음'),
    h('div', { class: 'small muted' }, [f.email, f.phone].filter(Boolean).join(' · ')),
    v.tags.length ? h('div', { class: 'tags' }, v.tags.slice(0, 4).map(t => h('span', { class: 'tag' }, '#' + t))) : null,
    h('div', { class: 'meta' }, visBadge(v.visibility), v.owned ? h('span', { class: 'badge' }, '내 명함') : h('span', { class: 'badge' }, `${v.owner.name} · ${v.owner.department}`),
      v.version_no > 1 ? h('span', { class: 'badge amber' }, `v${v.version_no}`) : null, v.has_image ? h('span', { class: 'badge' }, '이미지') : null));
}
export function cardTable(items) {
  return h('div', { class: 'tbl-wrap' }, h('table', { class: 'tbl' }, h('thead', null, h('tr', null, ['이름', '회사·기관', '부서', '직급/직책', '이메일', '공유', '소유자', '수정일'].map(x => h('th', { scope: 'col' }, x)))),
    h('tbody', null, items.map(v => {
      const f = v.fields;
      const tr = h('tr', { class: 'click', tabindex: '0', onclick: () => go('#/card/' + v.id), onkeydown: (e) => { if (e.key === 'Enter') go('#/card/' + v.id); } },
        h('td', null, h('b', null, f.name), v.favorite ? ' ★' : ''), h('td', null, f.company || f.company_en || ''), h('td', null, f.department || ''),
        h('td', null, [f.position, f.title].filter(Boolean).join(' / ')), h('td', null, f.email || ''), h('td', null, visBadge(v.visibility)),
        h('td', null, v.owned ? '나' : v.owner.name), h('td', null, fmtD(v.updated_at)));
      return tr;
    }))));
}
function viewToggle(mode, onChange) {
  const mk = (m, ico, label) => h('button', { type: 'button', 'aria-pressed': String(mode === m), title: label, 'aria-label': label, onclick: () => onChange(m) }, icon(ico));
  return h('div', { class: 'seg', role: 'group', 'aria-label': '보기 방식' }, mk('card', 'grid', '카드뷰'), mk('list', 'list', '리스트뷰'));
}
function pager(page, size, total, onPage) {
  const pages = Math.max(1, Math.ceil(total / size));
  if (pages <= 1) return null;
  return h('nav', { class: 'pager', 'aria-label': '페이지' }, button('이전', () => onPage(page - 1), { cls: 'sm' }), h('span', { class: 'small' }, `${page} / ${pages}`),
    button('다음', () => onPage(page + 1), { cls: 'sm' }));
}
function bars(data, label, value) {
  const max = Math.max(1, ...data.map(value));
  return h('div', { class: 'bars', role: 'img', 'aria-label': data.map(d => `${label(d)} ${value(d)}건`).join(', ') },
    data.map(d => { const i = h('i'); i.style.height = `${(value(d) / max) * 100}%`; return h('div', { class: 'b' }, h('em', null, value(d) || ''), i, h('span', null, label(d))); }));
}
function hbars(data, label, value, onClick) {
  const max = Math.max(1, ...data.map(value));
  return h('div', null, data.map(d => { const f = h('div', { class: 'fill' }); f.style.width = `${(value(d) / max) * 100}%`;
    return h('div', { class: 'hbar' }, onClick ? h('a', { class: 'nm', href: '#', onclick: (e) => { e.preventDefault(); onClick(d); } }, label(d)) : h('span', { class: 'nm' }, label(d)), h('div', { class: 'track' }, f), h('b', null, value(d))); }));
}

export function tableOf(headers, rows, panel = true) {
  const t = h('div', { class: 'tbl-wrap' }, h('table', { class: 'tbl' }, h('thead', null, h('tr', null, headers.map(x => h('th', { scope: 'col' }, x)))), h('tbody', null, rows)));
  return panel ? h('section', { class: 'panel' }, t) : t;
}

// ---------------- 대시보드 ----------------
export async function dashboardPage(el) {
  const d = await api('/dashboard');
  const c = d.counts;
  const kpi = (l, v, href) => h('a', { class: 'panel kpi', href }, h('div', { class: 'l' }, l), h('div', { class: 'v' }, v.toLocaleString()));
  el.replaceChildren(
    pageHead('통합 대시보드', `${state.me.display_name}님(${state.me.department})이 조회 권한을 가진 데이터만 집계합니다.`,
      h('a', { class: 'btn primary', href: '#/register' }, icon('scan'), 'AI 명함 등록')),
    h('div', { class: 'kpis' }, kpi('조회 가능 명함', c.visible, '#/search'), kpi('내 명함', c.mine, '#/mine'), kpi('공유받은 명함', c.shared, '#/shared'),
      kpi('등록 기관', c.organizations, '#/orgs'), kpi('최근 30일 변경', c.changed_30d, '#/history'), kpi('중복 검토 대상', c.duplicates_open, '#/duplicates')),
    h('div', { class: 'grid g2' },
      h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '월별 명함 등록 현황'), h('span', { class: 'small muted' }, '최근 12개월')),
        h('div', { class: 'panel-b' }, bars(d.monthly, m => m.month.slice(5) + '월', m => m.count))),
      h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '기관별 명함 현황'), h('a', { href: '#/orgs', class: 'small' }, '전체 보기')),
        h('div', { class: 'panel-b' }, d.by_org.length ? hbars(d.by_org, x => x.name, x => x.count) : empty('기관 데이터 없음'))),
      h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '최근 등록 명함')),
        h('div', { class: 'panel-b' }, d.recent.length ? h('div', { class: 'stack' }, d.recent.map(v => h('a', { href: '#/card/' + v.id, class: 'row between' },
          h('span', null, h('b', null, v.fields.name), ' ', h('span', { class: 'muted small' }, orgLine(v.fields))), visBadge(v.visibility))))
          : empty('등록된 명함이 없습니다', '첫 명함을 등록해 보세요', h('a', { class: 'btn primary', href: '#/register' }, '명함 등록')))),
      h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '공유 유형별 통계')),
        h('div', { class: 'panel-b' }, hbars(d.by_visibility, x => VIS[x.visibility][0], x => x.count))),
      h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '최근 업무 접촉'), h('a', { href: '#/interactions', class: 'small' }, '전체 보기')),
        h('div', { class: 'panel-b' }, d.recent_interactions.length ? h('div', { class: 'stack' }, d.recent_interactions.map(i => h('a', { href: '#/card/' + i.contact_id },
          h('b', null, `${i.met_on} · ${i.contact_name}`), h('div', { class: 'small muted' }, `${i.kind} · ${i.project || ''} — ${i.content}`)))) : empty('접촉 이력 없음'))),
      h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, 'AI 엔진 상태')),
        h('div', { class: 'panel-b stack' },
          h('div', { class: 'row between' }, h('span', null, 'OCR(로컬)'), state.me.ocr_engine ? h('span', { class: 'badge green' }, state.me.ocr_engine === 'paddle_onnx' ? 'PaddleOCR(ONNX) 로컬 동작' : state.me.ocr_engine) : h('span', { class: 'badge red' }, '사용 불가 · 직접 입력')),
          h('div', { class: 'row between' }, h('span', null, '내부 LLM(vLLM)'), state.me.llm.configured ? h('span', { class: 'badge green' }, '연동 설정됨') : h('span', { class: 'badge amber' }, '미연동 · 규칙 기반 동작')),
          h('p', { class: 'small muted' }, '외부 AI API·클라우드 OCR은 사용하지 않습니다.')))));
}

// ---------------- 명함 목록 ----------------
export async function listPage(el, scope, params = {}) {
  const titles = { mine: ['내 명함', '내가 등록한 명함입니다. 기본 공개 범위는 개인 비공개입니다.'], shared: ['공유 명함', '다른 임직원이 부서·전사·지정 공유한 명함입니다(허용된 항목만 표시).'],
    all: ['통합 검색', '조회 권한이 있는 명함 전체에서 검색합니다. 한글 초성(예: ㄱㅁㅈ), 전화번호 일부, 오타가 있는 기관명도 찾습니다.'] };
  const st = { q: params.q || '', tag: params.tag || '', org_id: params.org_id || '', visibility: '', date_from: '', date_to: '', sort: 'updated', page: 1,
    size: 24, scope: params.favorites ? 'favorites' : scope, view: state.me.preferences.view_mode || 'card' };
  const results = h('div');
  const q = h('input', { class: 'grow', type: 'search', placeholder: '이름, 기관, 부서, 이메일, 전화, 태그', value: st.q, 'aria-label': '검색어' });
  const sort = h('select', { 'aria-label': '정렬' }, [['updated', '최근 수정순'], ['created', '최근 등록순'], ['name', '이름순'], ['company', '기관명순']].map(([v, l]) => h('option', { value: v }, l)));
  const vis = h('select', { 'aria-label': '공유 범위 필터' }, h('option', { value: '' }, '전체 공유 범위'), Object.entries(VIS).map(([k, [l]]) => h('option', { value: k }, l)));
  const df = h('input', { type: 'date', 'aria-label': '등록 시작일' }), dt = h('input', { type: 'date', 'aria-label': '등록 종료일' });
  const tagSel = h('select', { 'aria-label': '태그 필터' }, h('option', { value: '' }, '전체 태그'));
  const tags = await api('/tags');
  for (const t of tags) tagSel.append(h('option', { value: t.name, selected: t.name === st.tag }, `#${t.name} (${t.count})`));
  const recent = h('div', { class: 'tags' });
  const load = async () => {
    Object.assign(st, { q: q.value.trim(), sort: sort.value, visibility: vis.value, date_from: df.value, date_to: dt.value, tag: tagSel.value });
    results.replaceChildren(h('div', { class: 'skeleton' }));
    const r = await api('/contacts', { query: { q: st.q, scope: st.scope, tag: st.tag, org_id: st.org_id, visibility: st.visibility, date_from: st.date_from, date_to: st.date_to, sort: st.sort, page: st.page, size: st.size } });
    const head = h('div', { class: 'row between' }, h('p', { class: 'small muted', 'aria-live': 'polite' }, `총 ${r.total}건`), viewToggle(st.view, async (m) => { st.view = m; state.me.preferences.view_mode = m; api('/preferences', { method: 'PUT', body: { view_mode: m } }); load(); }));
    results.replaceChildren(head, h('div', { class: 'mt' }),
      r.items.length ? (st.view === 'list' ? h('section', { class: 'panel' }, cardTable(r.items)) : h('div', { class: 'cards' }, r.items.map(cardTile)))
        : empty('검색 결과가 없습니다', st.q ? '검색어를 바꾸거나 필터를 해제해 보세요.' : (scope === 'mine' ? '명함을 등록해 보세요.' : '공유받은 명함이 없습니다.'),
          scope === 'mine' ? h('a', { class: 'btn primary', href: '#/register' }, '명함 등록') : null),
      pager(st.page, st.size, r.total, (p) => { st.page = p; load(); }));
    if (st.q && scope === 'all') { const me = await api('/auth/me'); renderRecent(me.preferences.recent_searches); }
  };
  const renderRecent = (list) => recent.replaceChildren(list.length ? h('span', { class: 'small muted' }, '최근 검색:') : null,
    list.map(x => h('button', { class: 'tag', type: 'button', onclick: () => { q.value = x; st.page = 1; load(); } }, x)));
  renderRecent(state.me.preferences.recent_searches || []);
  const trigger = debounce(() => { st.page = 1; load().catch(e => toast(e.message, 'err')); }, 350);
  q.addEventListener('input', trigger);
  for (const x of [sort, vis, df, dt, tagSel]) x.addEventListener('change', trigger);
  const [title, desc] = titles[st.scope === 'favorites' ? 'all' : scope];
  el.replaceChildren(pageHead(params.org_name ? `기관: ${params.org_name}` : title, desc, scope === 'mine' ? h('a', { class: 'btn primary', href: '#/register' }, icon('scan'), '명함 등록') : null),
    h('div', { class: 'toolbar' }, q, tagSel, vis, sort, h('label', { class: 'small muted' }, '등록일'), df, dt), scope === 'all' ? recent : null, results);
  await load();
}

// ---------------- 기관별 ----------------
export async function orgsPage(el) {
  const orgs = await api('/organizations');
  const q = h('input', { type: 'search', class: 'grow', placeholder: '기관명 검색', 'aria-label': '기관명 검색' });
  const body = h('div');
  const render = () => {
    const list = orgs.filter(o => !q.value || o.name.toLowerCase().includes(q.value.toLowerCase()));
    const rows = list.map(o => {
      const open = () => go(`#/search?org_id=${o.id}&org_name=${encodeURIComponent(o.name)}`);
      return h('tr', { class: 'click', tabindex: '0', onclick: open, onkeydown: (e) => { if (e.key === 'Enter') open(); } },
        h('td', null, h('b', null, o.name)), h('td', null, o.count), h('td', null, o.mine), h('td', null, o.people), h('td', { class: 'small' }, o.departments.join(', ')));
    });
    body.replaceChildren(list.length ? tableOf(['기관명', '조회 가능 명함', '내 명함', '인물 수', '주요 부서'], rows) : empty('기관이 없습니다'));
  };
  q.addEventListener('input', render);
  el.replaceChildren(pageHead('기관별 명함', '기관명을 정규화((주)·주식회사·공백 등 제거)해 같은 기관으로 묶습니다. 권한이 있는 명함만 집계됩니다.'), h('div', { class: 'toolbar' }, q), body);
  render();
}

// ---------------- 인물 ----------------
export async function personsPage(el) {
  const list = await api('/persons');
  const q = h('input', { type: 'search', class: 'grow', placeholder: '인물·기관 검색', 'aria-label': '인물 검색' });
  const body = h('div');
  const render = () => {
    const items = list.filter(p => !q.value || (p.name + p.company).toLowerCase().includes(q.value.toLowerCase()));
    body.replaceChildren(items.length ? h('div', { class: 'cards' }, items.map(p => h('button', { class: 'panel bcard', type: 'button', onclick: () => go('#/person/' + p.person_id) },
      h('div', { class: 'row' }, h('span', { class: 'avatar' }, initials(p.name)), h('div', { class: 'nm' }, p.name)),
      h('div', { class: 'org' }, [p.company, p.position].filter(Boolean).join(' · ')),
      h('div', { class: 'small muted' }, `연결 명함 ${p.contacts}건 · 보유자 ${p.owners.join(', ')}`),
      p.organizations.length > 1 ? h('span', { class: 'badge amber' }, `소속 이력 ${p.organizations.length}곳`) : null))) : empty('인물이 없습니다'));
  };
  q.addEventListener('input', render);
  el.replaceChildren(pageHead('통합 인물관리', '여러 임직원이 보유한 같은 인물의 명함과 버전을 하나의 인물로 묶어 봅니다. 내게 조회 권한이 있는 명함만 연결됩니다.'), h('div', { class: 'toolbar' }, q), body);
  render();
}
export async function personPage(el, { id }) {
  const p = await api('/persons/' + encodeURIComponent(id));
  const name = p.contacts[0]?.fields.name || '';
  el.replaceChildren(pageHead(`인물: ${name}`, '조회 권한이 있는 명함·버전으로 구성한 경력(소속·직급) 타임라인입니다.', h('a', { class: 'btn', href: '#/persons' }, '목록')),
    h('div', { class: 'grid g2' },
      h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '소속·직급 변천')), h('div', { class: 'panel-b' },
        h('ol', { class: 'timeline' }, p.career.map((c, i) => h('li', { class: i === p.career.length - 1 ? 'cur' : '' },
          h('b', null, [c.company, c.department].filter(Boolean).join(' · ') || '(비공개)'), h('div', null, [c.position, c.title].filter(Boolean).join(' / ')),
          h('div', { class: 'small muted' }, `${fmtD(c.date)} · ${c.change_type === 'CREATE' ? '최초 등록' : c.change_type}`)))))),
      h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, `연결된 명함 ${p.contacts.length}건`)), h('div', { class: 'panel-b' }, h('div', { class: 'cards' }, p.contacts.map(cardTile))))));
}

// ---------------- 중복 검토 ----------------
export async function duplicatesPage(el) {
  const [queue, merges] = await Promise.all([api('/duplicates'), api('/merges')]);
  const scan = button('내 명함 전체 재검사', async () => { const r = await api('/duplicates/scan', { method: 'POST' }); toast(`새 후보 ${r.added}건`, 'ok'); duplicatesPage(el); });
  const item = (d) => {
    const pick = h('select', { 'aria-label': '유지할 명함(병합 기준)' }, h('option', { value: d.existing.id }, `기존 명함 유지 (${d.existing.fields.name}, v${d.existing.version_no})`), h('option', { value: d.new.id }, `새 명함 유지 (${d.new.fields.name}, v${d.new.version_no})`));
    return h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('div', { class: 'row' }, h('span', { class: 'badge amber' }, d.label), h('span', { class: 'small muted' }, `점수 ${d.score} · ${d.reasons.join(', ')}`)), h('span', { class: 'small muted' }, fmt(d.created_at))),
      h('div', { class: 'panel-b stack' },
        h('div', { class: 'tbl-wrap' }, h('table', { class: 'tbl' }, h('thead', null, h('tr', null, h('th', null, '항목'), h('th', null, '기존 명함'), h('th', null, '새로 등록한 명함'))),
          h('tbody', null, [['name', '이름'], ['company', '회사·기관'], ['department', '부서'], ['position', '직급'], ['title', '직책'], ['mobile', '휴대전화'], ['phone', '사무실 전화'], ['email', '이메일']].map(([k, l]) => {
            const a = d.existing.fields[k] || '', b = d.new.fields[k] || '';
            return h('tr', { class: a !== b ? 'changed' : '' }, h('th', { scope: 'row' }, l), h('td', null, a), h('td', null, b));
          })))),
        h('div', { class: 'row between' }, h('div', { class: 'row' }, h('a', { class: 'btn sm', href: '#/card/' + d.existing.id }, '기존 명함 열기'), h('a', { class: 'btn sm', href: '#/card/' + d.new.id }, '새 명함 열기')),
          h('div', { class: 'row' }, button('별도 인물로 유지', async () => { await api(`/duplicates/${d.id}/dismiss`, { method: 'POST' }); toast('별도 인물로 유지합니다', 'ok'); duplicatesPage(el); }),
            pick, button('병합', async () => {
              const target = pick.value, source = target === d.new.id ? d.existing.id : d.new.id;
              if (!await confirmDlg('명함 병합', '선택한 명함을 기준으로 병합합니다. 다른 명함의 최신 값으로 빈 항목을 채우고 접촉 이력·태그를 옮깁니다. 병합 이력에서 언제든 되돌릴 수 있습니다.', { okLabel: '병합' })) return;
              await api('/merges', { method: 'POST', body: { target_id: target, source_id: source } }); toast('병합되었습니다(되돌리기 가능)', 'ok'); duplicatesPage(el);
            }, { cls: 'primary' })))));
  };
  const undo = (m) => button('병합 취소·복구', async () => {
    await api(`/merges/${m.id}/undo`, { method: 'POST' }); toast('병합을 취소하고 원래 명함을 복구했습니다', 'ok'); duplicatesPage(el);
  }, { cls: 'sm' });
  const mrow = (m) => h('tr', null, h('td', null, fmt(m.created_at)), h('td', null, m.target_name), h('td', null, m.source_name),
    h('td', null, m.undone_at ? h('span', { class: 'badge' }, `취소됨 ${fmt(m.undone_at)}`) : h('span', { class: 'badge green' }, '병합됨')),
    h('td', null, m.undone_at ? null : undo(m)));
  const mtable = merges.length
    ? h('table', { class: 'tbl' }, h('thead', null, h('tr', null, ['일시', '유지 명함', '병합된 명함', '상태', ''].map(x => h('th', null, x)))), h('tbody', null, merges.map(mrow)))
    : h('p', { class: 'muted' }, '병합 이력이 없습니다.');
  el.replaceChildren(pageHead('중복 검토', '등록 시 자동 탐지된 중복·동일 인물 후보입니다. 전화번호·이메일이 같아도 자동 확정하지 않으며 사용자가 결정합니다.', scan),
    queue.length ? h('div', { class: 'stack' }, queue.map(item)) : h('section', { class: 'panel' }, empty('검토할 중복 후보가 없습니다', '새 명함 등록 시 자동으로 검사합니다.')),
    h('section', { class: 'panel mt' }, h('div', { class: 'panel-h' }, h('h2', null, '병합 이력')), h('div', { class: 'panel-b' }, mtable)));
}

// ---------------- 네트워크 ----------------
export async function networkPage(el) {
  const g = await api('/network');
  const W = 1000, H = 600;
  const svg = s('svg', { class: 'net', viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': `업무 인맥 네트워크: 사용자·인물·기관 ${g.nodes.length}개 노드` });
  const N = g.nodes.map((n, i) => ({ ...n, x: W / 2 + Math.cos(i * 2.4) * (150 + (i % 7) * 25), y: H / 2 + Math.sin(i * 2.4) * (120 + (i % 5) * 25), vx: 0, vy: 0 }));
  const idx = Object.fromEntries(N.map((n, i) => [n.id, i]));
  const E = g.edges.filter(e => e.from in idx && e.to in idx).map(e => [idx[e.from], idx[e.to]]);
  for (let it = 0; it < 260; it++) { // 간단한 force-directed 배치
    for (let a = 0; a < N.length; a++) for (let b = a + 1; b < N.length; b++) {
      const dx = N[a].x - N[b].x, dy = N[a].y - N[b].y, d2 = Math.max(dx * dx + dy * dy, 30), f = 1800 / d2;
      N[a].vx += dx * f / 10; N[a].vy += dy * f / 10; N[b].vx -= dx * f / 10; N[b].vy -= dy * f / 10;
    }
    for (const [a, b] of E) { const dx = N[b].x - N[a].x, dy = N[b].y - N[a].y; N[a].vx += dx * 0.01; N[a].vy += dy * 0.01; N[b].vx -= dx * 0.01; N[b].vy -= dy * 0.01; }
    for (const n of N) { n.vx += (W / 2 - n.x) * 0.002; n.vy += (H / 2 - n.y) * 0.002; n.x = Math.min(W - 30, Math.max(30, n.x + n.vx * 0.5)); n.y = Math.min(H - 20, Math.max(20, n.y + n.vy * 0.5)); n.vx *= 0.6; n.vy *= 0.6; }
  }
  const color = { user: '#1d4ed8', person: '#0f766e', org: '#b45309' };
  for (const [a, b] of E) svg.append(s('line', { x1: N[a].x, y1: N[a].y, x2: N[b].x, y2: N[b].y, stroke: '#94a3b8', 'stroke-opacity': '.55' }));
  for (const n of N) {
    const gEl = s('g', { tabindex: '0', role: 'img', 'aria-label': `${{ user: '임직원', person: '인물', org: '기관' }[n.kind]} ${n.label}` },
      s('circle', { cx: n.x, cy: n.y, r: n.kind === 'org' ? 9 : n.kind === 'user' ? 8 : 6, fill: color[n.kind] }), s('text', { x: n.x + 11, y: n.y + 4 }, n.label));
    if (n.kind === 'person') { gEl.style.cursor = 'pointer'; gEl.addEventListener('click', () => go('#/person/' + n.id.slice(2))); gEl.addEventListener('keydown', e => { if (e.key === 'Enter') go('#/person/' + n.id.slice(2)); }); }
    svg.append(gEl);
  }
  el.replaceChildren(pageHead('업무 인맥 네트워크', '임직원(명함 보유자) — 외부 인물 — 소속 기관의 연결 관계입니다. 조회 권한이 있는 명함만 표시합니다.'),
    h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('div', { class: 'legend' }, h('span', null, h('i', { class: 'lg-u' }), '임직원'), h('span', null, h('i', { class: 'lg-p' }), '외부 인물(클릭 시 상세)'), h('span', null, h('i', { class: 'lg-o' }), '기관'))),
      h('div', { class: 'panel-b' }, g.nodes.length ? svg : empty('표시할 관계가 없습니다'))));
}

// ---------------- AI 인맥 검색 ----------------
export async function aiPage(el, params = {}) {
  const examples = ['AI 기반 발전설비 고장예측 관련 전문가를 찾아줘', '최근 2년간 데이터 관련 업무협의를 진행한 기관 담당자를 찾아줘', '신재생에너지 분야의 외부 협력기관을 정리해줘', '최근 담당자가 변경된 협력업체를 알려줘'];
  const q = h('input', { type: 'search', class: 'grow', placeholder: '자연어로 질문하세요', value: params.q || '', 'aria-label': 'AI 인맥 검색 질문' });
  const out = h('div', { 'aria-live': 'polite' });
  const run = async () => {
    if (!q.value.trim()) return;
    out.replaceChildren(h('div', { class: 'skeleton' }));
    const r = await api('/search/ai', { query: { q: q.value } });
    const ev = (e) => h('li', { class: 'small' }, e.type === 'interaction' ? `접촉 이력 ${e.date} (${e.kind}): ${e.text}` : e.type === 'change' ? `변경 ${fmtD(e.date)} · ${e.field}: ${e.text}` : `${e.field}: ${e.text}`,
      e.keyword ? h('span', { class: 'evi' }, `키워드 '${e.keyword}'`) : null);
    out.replaceChildren(
      h('div', { class: 'alert ' + (r.mode === 'llm' ? 'ok' : 'info') }, r.mode === 'llm' ? `내부 LLM 분석 결과 · ${r.summary}` : `규칙 기반 검색 (${r.llm.detail}) · 해석: 키워드 [${r.plan.keywords.join(', ')}]${r.plan.days ? ` · 최근 ${r.plan.days}일` : ''}${r.plan.want_changes ? ' · 변경 이력' : ''}${r.plan.want_interactions ? ' · 접촉 이력' : ''}`),
      r.groups.length ? h('section', { class: 'panel mt' }, h('div', { class: 'panel-h' }, h('h2', null, '기관별 정리')), h('div', { class: 'panel-b' },
        h('ul', null, r.groups.map(g => h('li', null, h('b', null, g.organization), ` — ${g.contact_ids.length}명`))))) : null,
      r.results.length ? h('div', { class: 'stack mt' }, r.results.map(x => h('section', { class: 'panel' }, h('div', { class: 'panel-b stack' },
        h('div', { class: 'row between' }, h('a', { href: '#/card/' + x.contact.id }, h('b', null, x.contact.fields.name), ' ', h('span', { class: 'muted' }, orgLine(x.contact.fields))), h('span', { class: 'badge blue' }, `관련도 ${x.score}`)),
        x.ai_reason ? h('p', null, x.ai_reason) : null,
        h('div', null, h('span', { class: 'small muted' }, '근거'), h('ul', null, x.evidence.map(ev)))))))
        : empty('조건에 맞는 인물이 없습니다', '권한이 있는 명함·접촉 이력에서만 찾습니다. 다른 표현으로 질문해 보세요.'));
  };
  const form = h('form', { class: 'toolbar', onsubmit: (e) => { e.preventDefault(); run().catch(x => toast(x.message, 'err')); } }, q, h('button', { class: 'btn primary', type: 'submit' }, icon('ai'), '검색'));
  el.replaceChildren(pageHead('AI 인맥 검색', '조회 권한이 있는 명함·업무 접촉 이력만 근거로 사용합니다. 존재하지 않는 인물이나 연락처는 생성하지 않습니다.'),
    h('div', { class: 'alert ' + (state.me.llm.configured ? 'ok' : 'warn') }, state.me.llm.configured ? '내부 LLM이 설정되어 있습니다. 권한 범위 내 후보만 내부 LLM에 전달합니다.' : '내부 LLM 미연동 상태입니다. 키워드·동의어·기간 해석 기반의 규칙 검색으로 동작합니다.'),
    h('div', { class: 'mt' }, form), h('div', { class: 'tags' }, examples.map(x => h('button', { class: 'tag', type: 'button', onclick: () => { q.value = x; run().catch(e => toast(e.message, 'err')); } }, x))), out);
  if (params.q) await run();
}

// ---------------- 변경 이력 ----------------
export async function historyPage(el) {
  const days = h('select', { 'aria-label': '기간' }, [[30, '최근 30일'], [90, '최근 90일'], [365, '최근 1년'], [3650, '전체']].map(([v, l]) => h('option', { value: v, selected: v === 365 }, l)));
  const body = h('div');
  const load = async () => {
    const r = await api('/history', { query: { days: days.value, size: 200 } });
    const rows = r.items.map(x => h('tr', { class: 'click', onclick: () => go('#/card/' + x.contact_id) },
      h('td', null, fmt(x.created_at)), h('td', null, h('b', null, x.name)), h('td', null, 'v' + x.version_no), h('td', null, x.label),
      h('td', { class: 'diff-old' }, x.old), h('td', { class: 'diff-new' }, x.new), h('td', null, x.changed_by)));
    body.replaceChildren(r.items.length ? tableOf(['일시', '명함', '버전', '항목', '변경 전', '변경 후', '수정자'], rows) : empty('변경 이력이 없습니다'));
  };
  days.addEventListener('change', load);
  el.replaceChildren(pageHead('변경 이력', '이직·승진·부서 이동·연락처 변경 등 명함 정보의 필드 단위 변경 기록입니다. 공유되지 않은 항목의 변경은 표시되지 않습니다.'), h('div', { class: 'toolbar' }, days), body);
  await load();
}

// ---------------- 업무 접촉 이력 ----------------
export async function interactionsPage(el) {
  const q = h('input', { type: 'search', class: 'grow', placeholder: '협의 내용·프로젝트·장소 검색', 'aria-label': '접촉 이력 검색' });
  const body = h('div');
  const load = async () => {
    const r = await api('/interactions', { query: { q: q.value, size: 200 } });
    const rows = r.items.map(i => h('tr', { class: 'click', onclick: () => go('#/card/' + i.contact_id) },
      h('td', null, i.met_on), h('td', null, h('b', null, i.contact_name)), h('td', null, i.kind), h('td', null, i.project), h('td', null, i.content),
      h('td', null, i.follow_up), h('td', null, i.author),
      h('td', null, i.visibility === 'SHARED' ? h('span', { class: 'badge blue' }, '공유') : h('span', { class: 'badge' }, '비공개'))));
    body.replaceChildren(r.items.length ? tableOf(['일자', '상대', '유형', '프로젝트', '협의 내용', '후속 조치', '작성자', '공개'], rows)
      : empty('접촉 이력이 없습니다', '명함 상세 화면에서 업무 접촉 이력을 등록할 수 있습니다.'));
  };
  q.addEventListener('input', debounce(load, 300));
  el.replaceChildren(pageHead('업무 접촉 이력', '만남·회의·업무협의 기록입니다. 내 기록과, 소유자가 공유 허용한 기록만 표시됩니다.'), h('div', { class: 'toolbar' }, q), body);
  await load();
}

// ---------------- 즐겨찾기 및 태그 ----------------
export async function favoritesPage(el) {
  const [fav, tags] = await Promise.all([api('/contacts', { query: { scope: 'favorites', size: 100 } }), api('/tags')]);
  el.replaceChildren(pageHead('즐겨찾기 및 태그', '자주 연락하는 인물을 즐겨찾기하고 업무 태그로 분류합니다.'),
    h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '업무 태그')), h('div', { class: 'panel-b' },
      tags.length ? h('div', { class: 'tags' }, tags.map(t => h('a', { class: 'tag', href: '#/search?tag=' + encodeURIComponent(t.name) }, `#${t.name} ${t.count}`))) : h('p', { class: 'muted' }, '태그가 없습니다'))),
    h('h2', { class: 'mt' }, `즐겨찾기 ${fav.total}건`), h('div', { class: 'mt' }, fav.items.length ? h('div', { class: 'cards' }, fav.items.map(cardTile)) : empty('즐겨찾기한 명함이 없습니다', '명함 상세 화면의 ☆ 버튼으로 추가하세요.')));
}

// ---------------- 인수인계 ----------------
export async function handoverPage(el) {
  const [list, users, mine] = await Promise.all([api('/handovers'), api('/users'), api('/contacts', { query: { scope: 'mine', size: 100 } })]);
  const to = h('select', { required: true, 'aria-label': '인수자' }, h('option', { value: '' }, '인수자 선택'), users.map(u => h('option', { value: u.id }, `${u.display_name} (${u.department})`)));
  const purpose = h('input', { required: true, placeholder: '예: 인사이동에 따른 대외협력 업무 인계', 'aria-label': '인수인계 목적' });
  const date = h('input', { type: 'date', required: true, value: new Date().toISOString().slice(0, 10), 'aria-label': '인수인계 일자' });
  const mobile = h('input', { type: 'checkbox' });
  const picks = mine.items.map(v => ({ v, cb: h('input', { type: 'checkbox', 'aria-label': `${v.fields.name} 선택` }), inter: h('input', { type: 'checkbox', checked: true, 'aria-label': '본인 작성 접촉 이력 포함' }) }));
  const create = button('인수인계 요청', async () => {
    const items = [];
    for (const p of picks.filter(p => p.cb.checked)) {
      let ids = [];
      if (p.inter.checked) ids = (await api(`/contacts/${p.v.id}/interactions`)).filter(i => i.mine).map(i => i.id);
      items.push({ contact_id: p.v.id, interaction_ids: ids });
    }
    if (!to.value || !purpose.value.trim() || !items.length) throw new Error('인수자·목적·대상 명함을 선택하세요');
    await api('/handovers', { method: 'POST', body: { to_user_id: to.value, purpose: purpose.value, handover_date: date.value, include_mobile: mobile.checked, items } });
    toast('인수인계를 요청했습니다. 인수자가 확인하면 완료됩니다', 'ok'); handoverPage(el);
  }, { cls: 'primary' });
  const row = (x) => h('tr', null, h('td', null, x.direction === 'sent' ? '보냄' : '받음'), h('td', null, x.direction === 'sent' ? x.to : x.from), h('td', null, x.handover_date),
    h('td', null, x.purpose), h('td', null, x.items.map(i => i.name).join(', ')), h('td', null, h('span', { class: 'badge ' + ({ PENDING: 'amber', ACCEPTED: 'green', REJECTED: 'red' }[x.status]) }, { PENDING: '확인 대기', ACCEPTED: '인수 완료', REJECTED: '반려' }[x.status])),
    h('td', null, x.direction === 'received' && x.status === 'PENDING' ? h('div', { class: 'row' }, button('인수 확인', async () => { const r = await api(`/handovers/${x.id}/accept`, { method: 'POST' }); toast(`${r.created}건이 내 명함함에 등록되었습니다`, 'ok'); handoverPage(el); }, { cls: 'sm primary' }),
      button('반려', async () => { await api(`/handovers/${x.id}/reject`, { method: 'POST' }); handoverPage(el); }, { cls: 'sm' })) : null));
  const listTbl = list.length ? tableOf(['구분', '상대', '일자', '목적', '대상', '상태', ''], list.map(row), false) : h('p', { class: 'muted' }, '인수인계 내역이 없습니다');
  const pickRows = picks.map(p => h('tr', null, h('td', null, p.cb), h('td', null, p.v.fields.name), h('td', null, orgLine(p.v.fields)), h('td', null, p.inter)));
  const pickTbl = mine.items.length ? tableOf(['선택', '이름', '소속', '접촉 이력 포함'], pickRows, false) : empty('인계할 내 명함이 없습니다');
  const formGrid = h('div', { class: 'form-grid' },
    h('label', { class: 'field' }, h('span', { class: 'req' }, '인수자'), to),
    h('label', { class: 'field' }, h('span', { class: 'req' }, '인수인계 일자'), date),
    h('label', { class: 'field full' }, h('span', { class: 'req' }, '인수인계 목적'), purpose));
  el.replaceChildren(pageHead('업무 인수인계', '인사이동·퇴직 시 업무상 필요한 명함과 접촉 이력을 후임자에게 넘깁니다. 개인 메모는 이전되지 않으며 휴대전화는 선택 시에만 포함됩니다.'),
    h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '인수인계 목록')), h('div', { class: 'panel-b' }, listTbl)),
    h('section', { class: 'panel mt' }, h('div', { class: 'panel-h' }, h('h2', null, '새 인수인계')),
      h('div', { class: 'panel-b stack' }, formGrid, h('label', { class: 'check' }, mobile, '휴대전화 번호 포함 (업무상 필요 시에만)'), pickTbl, h('div', { class: 'row end' }, create))));
}

// ---------------- 환경설정 ----------------
export async function settingsPage(el) {
  const me = await api('/auth/me');
  const cur = h('input', { type: 'password', autocomplete: 'current-password', 'aria-label': '현재 비밀번호' });
  const nw = h('input', { type: 'password', autocomplete: 'new-password', 'aria-label': '새 비밀번호' });
  const nw2 = h('input', { type: 'password', autocomplete: 'new-password', 'aria-label': '새 비밀번호 확인' });
  const theme = h('select', { 'aria-label': '화면 테마' }, h('option', { value: 'light', selected: me.preferences.theme === 'light' }, '화이트'), h('option', { value: 'dark', selected: me.preferences.theme === 'dark' }, '다크'));
  const view = h('select', { 'aria-label': '기본 보기' }, h('option', { value: 'card', selected: me.preferences.view_mode === 'card' }, '카드뷰'), h('option', { value: 'list', selected: me.preferences.view_mode === 'list' }, '리스트뷰'));
  el.replaceChildren(pageHead('환경설정', '개인 화면 설정과 계정 보안을 관리합니다.'),
    h('div', { class: 'grid g2' },
      h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '화면 설정')), h('div', { class: 'panel-b stack' },
        h('label', { class: 'field' }, '테마', theme), h('label', { class: 'field' }, '명함 목록 기본 보기', view),
        h('div', { class: 'row end' }, button('최초 이용 안내 다시 보기', async () => { await api('/preferences', { method: 'PUT', body: { onboarded: false } }); location.reload(); }),
          button('저장', async () => { await api('/preferences', { method: 'PUT', body: { theme: theme.value, view_mode: view.value } }); document.documentElement.dataset.theme = theme.value; state.me.preferences.view_mode = view.value; }, { cls: 'primary', ok: '저장되었습니다' })))),
      h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '비밀번호 변경')), h('div', { class: 'panel-b stack' },
        h('label', { class: 'field' }, '현재 비밀번호', cur), h('label', { class: 'field' }, '새 비밀번호 (10자 이상, 영문·숫자·특수문자)', nw), h('label', { class: 'field' }, '새 비밀번호 확인', nw2),
        h('div', { class: 'row end' }, button('변경', async () => { if (nw.value !== nw2.value) throw new Error('새 비밀번호가 일치하지 않습니다'); await api('/auth/password', { method: 'POST', body: { current: cur.value, new: nw.value } }); cur.value = nw.value = nw2.value = ''; }, { cls: 'primary', ok: '비밀번호가 변경되었습니다' })))),
      h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '내 계정')), h('div', { class: 'panel-b' },
        h('dl', { class: 'kv' }, h('dt', null, '아이디'), h('dd', null, me.username), h('dt', null, '이름'), h('dd', null, me.display_name), h('dt', null, '부서'), h('dd', null, me.department),
          h('dt', null, '역할'), h('dd', null, me.role === 'ADMIN' ? '관리자(운영 관리 전용 · 타인 명함 열람 권한 없음)' : '사용자'), h('dt', null, '실행 모드'), h('dd', null, me.mode === 'demo' ? 'DEMO MODE' : 'ENTERPRISE MODE')))),
      h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '개인정보 처리 안내')), h('div', { class: 'panel-b stack small' },
        h('p', null, '명함 이미지와 OCR 처리는 기관 내부 서버에서만 수행되며 외부 서비스로 전송되지 않습니다.'),
        h('p', null, '명함의 기본 공개 범위는 개인 비공개이며 개인 메모는 어떤 경우에도 공유되지 않습니다.'),
        h('p', null, '명함 삭제 시 버전 이력·접촉 이력·원본 이미지 파일이 함께 파기됩니다.')))));
}
