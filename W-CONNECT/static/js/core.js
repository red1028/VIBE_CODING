// 공통 유틸: 안전한 DOM 생성(textContent만 사용, innerHTML 미사용), API, 대화상자, 알림
export const state = { me: null, cfg: null, dirty: false, unread: 0 };

// DOM의 replaceChildren/append는 null을 "null" 문자열로 넣으므로, 조건부 렌더링을 위해 null·false를 걸러낸다
for (const m of ['replaceChildren', 'append']) {
  const orig = Element.prototype[m];
  Element.prototype[m] = function (...kids) { return orig.apply(this, kids.flat(Infinity).filter(k => k !== null && k !== undefined && k !== false)); };
}

export function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  if (attrs) for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'value') el.value = v;
    else if (k === 'checked' || k === 'disabled' || k === 'selected' || k === 'hidden' || k === 'multiple') el[k] = !!v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  add(el, kids);
  return el;
}
function add(el, kids) {
  for (const k of kids.flat(Infinity)) {
    if (k === null || k === undefined || k === false) continue;
    el.append(k instanceof Node ? k : document.createTextNode(String(k)));
  }
}
const SVGNS = 'http://www.w3.org/2000/svg';
export function s(tag, attrs, ...kids) {
  const el = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs || {})) el.setAttribute(k, v);
  for (const k of kids.flat()) if (k != null) el.append(k instanceof Node ? k : document.createTextNode(String(k)));
  return el;
}
const ICONS = {
  dash: 'M3 13h8V3H3zm0 8h8v-6H3zm10 0h8V11h-8zm0-18v6h8V3z', scan: 'M4 7V4h3M17 4h3v3M20 17v3h-3M7 20H4v-3M7 12h10',
  card: 'M3 5h18v14H3zM7 10h5M7 14h8M15 9h2', share: 'M18 8a3 3 0 1 0-3-3M6 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM18 22a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM8.6 13.5l6.8 4M15.4 6.5l-6.8 4',
  org: 'M3 21h18M5 21V7l7-4 7 4v14M9 9h1M14 9h1M9 13h1M14 13h1M9 17h6', person: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21a8 8 0 0 1 16 0',
  dup: 'M8 8h12v12H8zM4 16V4h12', net: 'M5 5m-2 0a2 2 0 1 0 4 0 2 2 0 1 0-4 0M19 5m-2 0a2 2 0 1 0 4 0 2 2 0 1 0-4 0M12 19m-2 0a2 2 0 1 0 4 0 2 2 0 1 0-4 0M6.5 6.5l4.5 11M17.5 6.5L13 17.5M7 5h10',
  ai: 'M12 3l2.2 5.8L20 11l-5.8 2.2L12 19l-2.2-5.8L4 11l5.8-2.2z', send: 'M22 2L11 13M22 2l-7 20-4-9-9-4z', hist: 'M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7v5l3 2',
  talk: 'M21 12a8 8 0 0 1-11.6 7.1L4 21l1.9-5.4A8 8 0 1 1 21 12z', star: 'M12 3l2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.3 6.4 20.2l1.1-6.2L3 9.6l6.2-.9z',
  hand: 'M7 11V6a2 2 0 0 1 4 0v5M11 10V4a2 2 0 0 1 4 0v6M15 10V6a2 2 0 0 1 4 0v8a7 7 0 0 1-7 7h-1a7 7 0 0 1-6-3.4L3 14a2 2 0 0 1 3.4-2L7 13',
  admin: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z', gear: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-2.9 1.2V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-2.9-1.2l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1A1.7 1.7 0 0 0 3 14H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.2-2.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1A1.7 1.7 0 0 0 10 3V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 2.9 1.2l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1A1.7 1.7 0 0 0 21 10h.1a2 2 0 1 1 0 4z',
  search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM21 21l-5-5', bell: 'M18 8a6 6 0 1 0-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 0 1-3.4 0',
  menu: 'M3 6h18M3 12h18M3 18h18', moon: 'M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z', sun: 'M12 17a5 5 0 1 0 0-10 5 5 0 0 0 0 10zM12 1v2M12 21v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M1 12h2M21 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4',
  upload: 'M12 16V4M7 9l5-5 5 5M4 20h16', camera: 'M4 8h3l2-3h6l2 3h3v12H4zM12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8z', edit: 'M4 20h4L19 9l-4-4L4 16zM14 6l4 4',
  trash: 'M3 6h18M8 6V4h8v2M6 6l1 14h10l1-14', phone: 'M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6A19.8 19.8 0 0 1 2.1 4.2 2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 1.9.7 2.8a2 2 0 0 1-.5 2.1L8 9.9a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.8.7a2 2 0 0 1 1.7 2z',
  mail: 'M3 5h18v14H3zM3 6l9 7 9-7', rot: 'M21 12a9 9 0 1 1-3-6.7L21 8M21 3v5h-5', crop: 'M6 2v16h16M2 6h16v16', x: 'M6 6l12 12M18 6L6 18',
  logout: 'M9 21H5V3h4M16 17l5-5-5-5M21 12H9', chev: 'M15 18l-6-6 6-6', grid: 'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z', list: 'M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01',
};
export function icon(name, label) {
  const svg = s('svg', { class: 'ic', viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': '1.9', 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': label ? 'false' : 'true' });
  if (label) svg.setAttribute('aria-label', label);
  svg.append(s('path', { d: ICONS[name] || '' }));
  return svg;
}

export class ApiError extends Error { constructor(status, msg) { super(msg); this.status = status; } }
export async function api(path, { method = 'GET', body, query } = {}) {
  const opts = { method, headers: { 'X-WC-Request': '1' }, credentials: 'same-origin' };
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
  let url = '/api' + path;
  if (query) {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v !== '' && v !== null && v !== undefined) q.set(k, v);
    if ([...q].length) url += '?' + q;
  }
  let r;
  try { r = await fetch(url, opts); } catch { throw new ApiError(0, '서버에 연결할 수 없습니다. 네트워크 상태를 확인하세요'); }
  if (r.status === 401 && !path.startsWith('/auth/login')) {
    state.me = null; window.dispatchEvent(new Event('wc:logout'));
    throw new ApiError(401, '세션이 만료되었습니다. 다시 로그인하세요');
  }
  const ct = r.headers.get('content-type') || '';
  const data = ct.includes('json') ? await r.json().catch(() => ({})) : null;
  if (!r.ok) throw new ApiError(r.status, (data && typeof data.detail === 'string') ? data.detail : `요청 실패 (${r.status})`);
  return data;
}

export function toast(msg, kind = '') {
  const t = h('div', { class: 'toast ' + kind, role: kind === 'err' ? 'alert' : 'status' }, h('span', null, msg));
  document.getElementById('toasts').append(t);
  setTimeout(() => t.remove(), kind === 'err' ? 7000 : 3800);
}

/** 버튼 비동기 처리: 중복 클릭 방지 + 로딩 표시 + 오류 알림 */
export function act(btn, fn, okMsg) {
  return async (e) => {
    e?.preventDefault?.();
    if (btn.disabled) return;
    btn.disabled = true; btn.setAttribute('aria-busy', 'true');
    try { const r = await fn(e); if (okMsg) toast(okMsg, 'ok'); return r; }
    catch (err) { if (err.status !== 401) toast(err.message, 'err'); }
    finally { btn.disabled = false; btn.removeAttribute('aria-busy'); }
  };
}
export function button(label, fn, { cls = '', ico, ok, title, type = 'button' } = {}) {
  const b = h('button', { class: 'btn ' + cls, type, title: title || null, 'aria-label': (!label && title) ? title : null }, ico ? icon(ico) : null, label);
  if (fn) b.addEventListener('click', act(b, fn, ok));
  return b;
}

export function dialog(title, body, { wide = false, actions = [], onClose } = {}) {
  const close = button('', () => d.close(), { cls: 'ghost icon', ico: 'x', title: '닫기' });
  const d = h('dialog', { class: wide ? 'wide' : '', 'aria-label': title },
    h('div', { class: 'dh' }, h('h2', null, title), close), h('div', { class: 'db' }, body),
    actions.length ? h('div', { class: 'df' }, actions) : null);
  d.addEventListener('close', () => { d.remove(); onClose?.(); });
  document.body.append(d); d.showModal();
  return d;
}
export function confirmDlg(title, message, { okLabel = '확인', danger = false } = {}) {
  return new Promise((res) => {
    let result = false;
    const ok = h('button', { class: 'btn ' + (danger ? 'danger solid' : 'primary'), type: 'button' }, okLabel);
    const cancel = h('button', { class: 'btn', type: 'button' }, '취소');
    const d = dialog(title, h('p', null, message), { actions: [cancel, ok], onClose: () => res(result) });
    ok.onclick = () => { result = true; d.close(); };
    cancel.onclick = () => d.close();
    cancel.focus();
  });
}

const KST = new Intl.DateTimeFormat('ko-KR', { timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false });
const KSTD = new Intl.DateTimeFormat('ko-KR', { timeZone: 'Asia/Seoul', year: 'numeric', month: '2-digit', day: '2-digit' });
export const fmt = (iso) => iso ? KST.format(new Date(iso)) : '-';
export const fmtD = (iso) => iso ? (iso.length === 10 ? iso : KSTD.format(new Date(iso))) : '-';
export const VIS = { PRIVATE: ['개인 비공개', ''], DEPARTMENT: ['부서 공유', 'blue'], ORGANIZATION: ['전사 공유', 'green'], SELECTED: ['지정 공유', 'amber'] };
export const visBadge = (v) => h('span', { class: 'badge ' + VIS[v][1] }, VIS[v][0]);
export const FIELDS = [
  ['name', '이름', true], ['name_en', '영문 이름'], ['company', '회사·기관명'], ['company_en', '영문 회사명'], ['department', '부서'],
  ['position', '직급'], ['title', '직책'], ['mobile', '휴대전화'], ['phone', '사무실 전화'], ['fax', '팩스'], ['email', '이메일'],
  ['website', '홈페이지'], ['postal_code', '우편번호'], ['address', '주소', false, true], ['expertise', '자격·전문분야', false, true],
];
export const SHARE_GROUPS = [['org', '회사·기관·주소'], ['position', '부서·직급·전문분야'], ['phone', '업무용 전화·팩스'], ['mobile', '휴대전화'],
  ['email', '이메일'], ['image', '원본 이미지'], ['tags', '업무 태그'], ['work_memo', '업무 메모'], ['interactions', '접촉 이력(공유 표시분)']];

export function empty(title, msg, action) { return h('div', { class: 'empty' }, h('b', null, title), h('p', null, msg || ''), action ? h('div', { class: 'row center' }, action) : null); }
export function setDirty(v) { state.dirty = v; }
export function pageHead(title, desc, ...actions) { return h('div', { class: 'page-head' }, h('div', null, h('h1', null, title), desc ? h('p', null, desc) : null), h('div', { class: 'row' }, actions)); }
export function skeleton(n = 3) { return h('div', { class: 'cards' }, Array.from({ length: n }, () => h('div', { class: 'skeleton' }))); }
export function imgEl(id, alt, rev) { return h('img', { src: `/api/images/${encodeURIComponent(id)}${rev ? '?r=' + rev : ''}`, alt, loading: 'lazy' }); }
export function initials(n) { return (n || '?').trim().slice(0, 1).toUpperCase(); }
export function go(hash) { location.hash = hash; }
export function debounce(fn, ms = 300) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
