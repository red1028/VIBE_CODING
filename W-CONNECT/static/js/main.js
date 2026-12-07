import { h, icon, api, state, toast, button, fmt, initials, go, confirmDlg, setDirty, dialog } from './core.js';
import * as P from './pages.js';
import { registerPage } from './register.js';
import { detailPage } from './detail.js';
import { adminPage } from './admin.js';
import { assistant } from './assist.js';

const NAV = [
  ['업무', [['dashboard', '통합 대시보드', 'dash'], ['register', 'AI 명함 등록', 'scan'], ['mine', '내 명함', 'card'], ['shared', '공유 명함', 'share']]],
  ['인맥 자산', [['orgs', '기관별 명함', 'org'], ['persons', '통합 인물관리', 'person'], ['duplicates', '중복 검토', 'dup'], ['network', '업무 인맥 네트워크', 'net'], ['ai', 'AI 인맥 검색', 'ai']]],
  ['이력', [['history', '변경 이력', 'hist'], ['interactions', '업무 접촉 이력', 'talk'], ['favorites', '즐겨찾기 및 태그', 'star'], ['handover', '업무 인수인계', 'hand']]],
  ['시스템', [['admin', '관리자', 'admin', 'ADMIN'], ['settings', '환경설정', 'gear']]],
];
const ROUTES = {
  dashboard: P.dashboardPage, register: registerPage, mine: (el, q) => P.listPage(el, 'mine', q), shared: (el, q) => P.listPage(el, 'shared', q),
  search: (el, q) => P.listPage(el, 'all', q), orgs: P.orgsPage, persons: P.personsPage, person: P.personPage, duplicates: P.duplicatesPage,
  network: P.networkPage, ai: P.aiPage, history: P.historyPage, interactions: P.interactionsPage, favorites: P.favoritesPage,
  handover: P.handoverPage, admin: adminPage, settings: P.settingsPage, card: detailPage,
};
const root = document.getElementById('root');
let shell = null;

function applyTheme(t) { document.documentElement.dataset.theme = t === 'dark' ? 'dark' : 'light'; }

async function loginView() {
  shell = null;
  const cfg = state.cfg || await api('/public/config').catch(() => ({}));
  state.cfg = cfg;
  const user = h('input', { name: 'username', autocomplete: 'username', required: true, id: 'lu' });
  const pw = h('input', { name: 'password', type: 'password', autocomplete: 'current-password', required: true, id: 'lp' });
  const err = h('div', { class: 'alert err', role: 'alert', hidden: true });
  const submit = h('button', { class: 'btn primary', type: 'submit' }, '로그인');
  const form = h('form', { 'aria-label': '로그인' },
    h('div', null, h('div', { class: 'brand-mark' }, 'W'), h('h1', { class: 'mt' }, `${cfg.brand || 'W-CONNECT'} 로그인`),
      h('p', { class: 'muted' }, `${cfg.org_name || ''} 업무 인맥·명함관리 플랫폼`)),
    cfg.mode === 'demo' ? h('div', { class: 'alert warn' }, h('b', null, 'DEMO MODE'), ' · 가상 데이터 전용입니다. 실제 개인정보를 입력하지 마세요.') : null,
    err,
    h('label', { class: 'field', for: 'lu' }, '아이디', user),
    h('label', { class: 'field', for: 'lp' }, '비밀번호', pw), submit,
    cfg.demo_accounts?.length ? h('div', { class: 'stack' }, h('p', { class: 'small muted' }, `시연 계정 (비밀번호: ${cfg.demo_password})`),
      h('div', { class: 'demo-accts' }, cfg.demo_accounts.map(a => h('button', { type: 'button', 'data-user': a.username, onclick: () => { user.value = a.username; pw.value = cfg.demo_password; form.requestSubmit(); } },
        h('b', null, a.display_name), h('small', null, `${a.username} · ${a.department}${a.role === 'ADMIN' ? ' · 관리자' : ''}`))))) : null,
    h('p', { class: 'small muted' }, `v${cfg.version || ''} · 모든 데이터는 기관 내부 서버에만 저장됩니다`));
  form.addEventListener('submit', async (e) => {
    e.preventDefault(); err.hidden = true; submit.disabled = true;
    try { await api('/auth/login', { method: 'POST', body: { username: user.value, password: pw.value } }); await boot(); }
    catch (x) { err.textContent = x.message; err.hidden = false; pw.select(); }
    finally { submit.disabled = false; }
  });
  root.replaceChildren(h('div', { class: 'login' },
    h('section', { class: 'hero' }, h('div', { class: 'brand' }, h('div', { class: 'brand-mark' }, 'W'), h('div', null, h('b', null, 'W-CONNECT'), h('small', null, 'Enterprise AI Business Network Platform'))),
      h('h1', null, '개인에게 머물던 업무 인맥을', h('br'), '조직의 지속 가능한 자산으로'),
      h('ul', null, h('li', null, '폐쇄망 로컬 OCR(PaddleOCR 모델)로 명함을 외부 전송 없이 인식'), h('li', null, '동일 인물·소속 변경 자동 탐지와 버전 이력 관리'),
        h('li', null, '개인·부서·전사·지정 공유와 필드 단위 공개 범위'), h('li', null, '인사이동 시 업무 인맥·접촉 이력 인수인계'))),
    h('section', { class: 'formside' }, form)));
  root.removeAttribute('aria-busy');
  user.focus();
}

function buildShell() {
  const me = state.me;
  const app = h('div', { class: 'app' + (localStorage.getItem('wc.side') === 'c' ? ' collapsed' : '') });
  const nav = h('nav', { class: 'nav', 'aria-label': '주 메뉴' });
  for (const [group, items] of NAV) {
    const vis = items.filter(i => !i[3] || i[3] === me.role);
    if (!vis.length) continue;
    nav.append(h('div', { class: 'group' }, group));
    for (const [id, label, ico] of vis) nav.append(h('a', { href: '#/' + id, 'data-nav': id, title: label }, icon(ico), h('span', null, label),
      id === 'duplicates' ? h('span', { class: 'badge count', id: 'dupcount', hidden: true }) : null));
  }
  const side = h('aside', { class: 'sidebar' }, h('a', { class: 'brand', href: '#/dashboard' }, h('div', { class: 'brand-mark' }, 'W'),
    h('div', null, h('b', null, state.cfg?.brand || 'W-CONNECT'), h('small', null, state.cfg?.org_name || ''))), nav,
    h('div', { class: 'side-foot' }, `v${state.cfg?.version || ''} · ${me.mode === 'demo' ? 'DEMO MODE' : 'ENTERPRISE'}`));
  const q = h('input', { type: 'search', placeholder: '이름·기관·부서·태그·전화번호 통합 검색 (초성 가능)', 'aria-label': '통합 검색', id: 'gsearch' });
  const sform = h('form', { class: 'search', role: 'search', onsubmit: (e) => { e.preventDefault(); go('#/search?q=' + encodeURIComponent(q.value.trim())); } }, icon('search'), q);
  const bellCount = h('span', { class: 'badge count', hidden: true });
  const bellBtn = h('button', { class: 'btn ghost icon rel', type: 'button', 'aria-label': '알림', 'aria-haspopup': 'true' }, icon('bell'), bellCount);
  const bellWrap = h('div', { class: 'rel' }, bellBtn);
  bellBtn.onclick = () => toggleMenu(bellWrap, async () => {
    const list = await api('/notifications');
    await api('/notifications/read-all', { method: 'POST' }); bellCount.hidden = true;
    return h('div', { class: 'notif' }, list.length ? list.map(n => h('a', { href: n.link || '#/dashboard', class: n.read ? '' : 'unread' }, n.message, h('div', { class: 'small muted' }, fmt(n.created_at))))
      : h('p', { class: 'muted small' }, '새 알림이 없습니다'));
  });
  const theme = button('', async () => { const t = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark'; applyTheme(t); await api('/preferences', { method: 'PUT', body: { theme: t } }); }, { cls: 'ghost icon', ico: 'moon', title: '다크 모드 전환' });
  const profBtn = h('button', { class: 'profile', type: 'button', 'aria-haspopup': 'true', 'aria-label': '사용자 메뉴' }, h('span', { class: 'avatar' }, initials(me.display_name)), h('span', { class: 'pname' }, `${me.display_name} · ${me.department}`));
  const prof = h('div', { class: 'rel' }, profBtn);
  profBtn.onclick = () => toggleMenu(prof, async () => h('div', null,
    h('div', { class: 'small muted' }, `${me.username} · ${me.role === 'ADMIN' ? '관리자' : '사용자'}`),
    h('a', { href: '#/settings' }, '환경설정 · 비밀번호 변경'),
    h('button', { type: 'button', onclick: logout }, '로그아웃')));
  const toggle = button('', () => {
    if (matchMedia('(max-width:760px)').matches) app.classList.toggle('mnav');
    else { app.classList.toggle('collapsed'); localStorage.setItem('wc.side', app.classList.contains('collapsed') ? 'c' : ''); }
  }, { cls: 'ghost icon', ico: 'menu', title: '메뉴 펼치기/접기' });
  const content = h('main', { class: 'content', id: 'content', tabindex: '-1' });
  const ai = assistant(app);
  app.append(side, h('div', { class: 'main' }, h('header', { class: 'topbar' }, toggle, sform,
    h('div', { class: 'top-actions' }, me.mode === 'demo' ? h('span', { class: 'demo-badge', title: '가상 데이터 시연 모드' }, 'DEMO MODE') : null,
      ai.btn, theme, bellWrap, prof)), content), ai.panel);
  app.addEventListener('click', (e) => { if (e.target.closest('.nav a')) app.classList.remove('mnav'); });
  root.replaceChildren(app);
  root.removeAttribute('aria-busy');
  shell = { app, content, bellCount, q };
  refreshCounts();
}

async function refreshCounts() {
  if (!shell) return;
  try {
    const me = await api('/auth/me');
    shell.bellCount.hidden = !me.unread; shell.bellCount.textContent = me.unread;
    const d = await api('/duplicates');
    const el = document.getElementById('dupcount');
    if (el) { el.hidden = !d.length; el.textContent = d.length; }
  } catch { /* noop */ }
}

let openMenu = null;
async function toggleMenu(wrap, build) {
  if (openMenu) { const was = openMenu.parentElement === wrap; openMenu.remove(); openMenu = null; if (was) return; }
  try {
    const m = h('div', { class: 'menu', role: 'menu' }, await build());
    wrap.append(m); openMenu = m;
  } catch (e) { toast(e.message, 'err'); }
}
document.addEventListener('click', (e) => { if (openMenu && !e.target.closest('.rel')) { openMenu.remove(); openMenu = null; } });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && openMenu) { openMenu.remove(); openMenu = null; } });

async function logout() {
  try { await api('/auth/logout', { method: 'POST' }); } catch { /* 이미 만료 */ }
  state.me = null; location.hash = '#/dashboard'; loginView();
}

let lastHash = location.hash;
async function route() {
  if (!state.me || !shell) return;
  const raw = location.hash.replace(/^#\/?/, '') || 'dashboard';
  const [pathPart, qs] = raw.split('?');
  const [name, arg] = pathPart.split('/');
  const fn = ROUTES[name];
  const params = Object.fromEntries(new URLSearchParams(qs || ''));
  if (arg) params.id = decodeURIComponent(arg);
  for (const a of shell.app.querySelectorAll('.nav a')) {
    const navId = a.dataset.nav;
    if (navId === name || (name === 'card' && navId === 'mine') || (name === 'person' && navId === 'persons')) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  }
  if (name === 'search') shell.q.value = params.q || '';
  const el = shell.content;
  el.replaceChildren(h('div', { class: 'skeleton' }));
  if (!fn) { el.replaceChildren(h('div', { class: 'empty' }, h('b', null, '페이지를 찾을 수 없습니다'), h('a', { href: '#/dashboard' }, '대시보드로 이동'))); return; }
  try {
    setDirty(false);
    await fn(el, params);
    document.title = (el.querySelector('h1')?.textContent || 'W-CONNECT') + ' · W-CONNECT';
  } catch (e) {
    if (e.status === 401) return;
    el.replaceChildren(h('div', { class: 'empty' }, h('b', null, e.status === 404 ? '조회 권한이 없거나 존재하지 않는 항목입니다' : '화면을 불러오지 못했습니다'), h('p', null, e.message),
      h('div', { class: 'row center' }, button('다시 시도', () => route()), h('a', { class: 'btn', href: '#/dashboard' }, '대시보드'))));
  }
  el.focus({ preventScroll: true });
  window.scrollTo(0, 0);
  refreshCounts();
}
window.addEventListener('hashchange', async () => {
  if (state.dirty) {
    const target = location.hash;
    history.replaceState(null, '', lastHash);
    const ok = await confirmDlg('저장하지 않은 변경사항', '저장하지 않은 변경사항이 있습니다. 이동하면 변경 내용이 사라집니다. 이동할까요?', { okLabel: '이동' });
    if (!ok) return;
    setDirty(false); history.replaceState(null, '', target);
  }
  lastHash = location.hash;
  route();
});
window.addEventListener('beforeunload', (e) => { if (state.dirty) { e.preventDefault(); e.returnValue = ''; } });
window.addEventListener('wc:logout', () => { if (shell) { toast('세션이 만료되었습니다. 다시 로그인하세요', 'err'); loginView(); } });
window.addEventListener('wc:counts', refreshCounts);

async function boot() {
  try {
    state.cfg = await api('/public/config');
    if (!(await api('/auth/status')).authenticated) throw new Error('login');
    state.me = await api('/auth/me');
  } catch { applyTheme('light'); return loginView(); }
  applyTheme(state.me.preferences.theme);
  buildShell();
  if (!location.hash || location.hash === '#/') location.hash = '#/dashboard';
  lastHash = location.hash;
  await route();
  if (state.me.must_change_password) toast('임시 비밀번호로 로그인했습니다. 환경설정에서 비밀번호를 변경하세요', 'err');
  if (!state.me.preferences.onboarded) onboarding();
}

function onboarding() {
  const steps = [['1. AI 명함 등록', '명함 이미지(JPG/PNG/WebP/PDF)를 올리거나 촬영하면 로컬 OCR이 문자를 인식하고 항목을 추출합니다. 결과는 반드시 검토 후 저장합니다.'],
    ['2. 중복·변경 자동 확인', '저장 전에 동일 이미지, 동일 인물, 직급·소속 변경을 자동으로 비교해 기존 명함 새 버전 등록 등을 선택할 수 있습니다.'],
    ['3. 필요한 만큼만 공유', '기본은 개인 비공개입니다. 부서·전사·지정 사용자 공유와 휴대전화·이미지 등 필드별 공개 여부를 선택하세요.'],
    ['4. 인맥을 조직 자산으로', '업무 접촉 이력을 남기고 인사이동 시 인수인계 기능으로 후임자에게 전달합니다.']];
  const ok = h('button', { class: 'btn primary', type: 'button' }, '시작하기');
  const d = dialog('W-CONNECT 시작 안내', h('div', { class: 'stack' }, steps.map(([t, x]) => h('div', null, h('h3', null, t), h('p', { class: 'muted' }, x)))),
    { actions: [ok], onClose: () => api('/preferences', { method: 'PUT', body: { onboarded: true } }).catch(() => {}) });
  ok.onclick = () => d.close();
}

boot();
