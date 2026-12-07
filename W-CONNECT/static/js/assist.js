// AI 도우미: 모든 화면 오른쪽에서 여닫는 대화형 패널.
// 답변은 서버 /api/search/ai(권한 범위 안의 명함·접촉 이력만 근거, 내부 LLM 연동 시 LLM 요약)를 그대로 보여 준다.
// 대화 내용은 메모리에만 두고(브라우저 저장소 미사용) 로그아웃·새로고침 시 사라진다.
import { h, icon, api, state, toast } from './core.js';

const EXAMPLES = ['신재생에너지 분야 협력기관 담당자', '최근 담당자가 변경된 협력업체', '수소 관련 업무협의 이력'];

function orgLine(f) { return [f.company, f.department, f.position].filter(Boolean).join(' · '); }

function evidenceText(e) {
  if (e.type === 'interaction') return `접촉 이력 ${e.date} (${e.kind}): ${e.text}`;
  if (e.type === 'change') return `변경 · ${e.field}: ${e.text}`;
  return `${e.field}: ${e.text}`;
}

function answer(q, r) {
  const n = r.results.length;
  const head = r.mode === 'llm' ? '내부 LLM 요약' : '규칙 기반 해석';
  const lines = [];
  if (r.mode === 'llm' && r.summary) lines.push(r.summary);
  else {
    const cond = [`키워드 [${r.plan.keywords.join(', ')}]`, r.plan.days ? `최근 ${r.plan.days}일` : '', r.plan.want_changes ? '변경 이력' : '', r.plan.want_interactions ? '접촉 이력' : ''].filter(Boolean).join(' · ');
    lines.push(n ? `내가 볼 수 있는 명함·접촉 이력에서 ${n}명을 찾았습니다. (${cond})` : `조건에 맞는 인물을 찾지 못했습니다. (${cond}) 권한이 있는 자료에서만 찾으므로 다른 표현으로 물어보세요.`);
    if (r.groups.length) lines.push('기관별: ' + r.groups.slice(0, 4).map(g => `${g.organization} ${g.contact_ids.length}명`).join(', '));
  }
  return h('div', { class: 'msg bot' },
    h('div', { class: 'small muted' }, head),
    lines.map(t => h('p', null, t)),
    r.results.slice(0, 4).map(x => h('div', { class: 'hit' },
      h('a', { href: '#/card/' + x.contact.id }, h('b', null, x.contact.fields.name || '(이름 없음)'), ' ', h('span', { class: 'muted small' }, orgLine(x.contact.fields))),
      h('ul', null, x.evidence.slice(0, 2).map(e => h('li', { class: 'small' }, evidenceText(e)))))),
    n ? h('a', { class: 'small', href: '#/ai?q=' + encodeURIComponent(q) }, `AI 인맥 검색에서 전체 결과 보기 (${n}명)`) : null);
}

export function assistant(app) {
  const log = h('div', { class: 'assist-log', role: 'log', 'aria-live': 'polite', 'aria-label': 'AI 도우미 대화' },
    h('div', { class: 'msg bot' }, h('p', null, '명함·업무 인맥에 대해 물어보세요.'),
      h('p', { class: 'small muted' }, state.me.llm?.configured ? '내부 LLM이 권한 범위 안의 후보만 받아 요약합니다.' : '내부 LLM 미연동: 키워드·동의어·기간을 해석하는 규칙 기반으로 답합니다.'),
      h('p', { class: 'small muted' }, '내가 조회할 수 있는 명함·접촉 이력만 근거로 사용합니다.')));
  const q = h('input', { type: 'text', class: 'grow', placeholder: '예: 수소 관련 협의한 담당자', 'aria-label': 'AI 도우미에게 질문', maxlength: '300' });
  const send = h('button', { class: 'btn primary', type: 'submit', 'aria-label': '질문 보내기' }, icon('send'), '보내기');
  const ask = async (text) => {
    text = (text || '').trim();
    if (!text) return;
    q.value = '';
    log.append(h('div', { class: 'msg me' }, text));
    const wait = h('div', { class: 'msg bot pending' }, '찾는 중…');
    log.append(wait);
    log.scrollTop = log.scrollHeight;
    send.disabled = true;
    try {
      wait.replaceWith(answer(text, await api('/search/ai', { query: { q: text } })));
    } catch (e) {
      wait.replaceWith(h('div', { class: 'msg bot err' }, e.message));
      if (e.status !== 401) toast(e.message, 'err');
    } finally {
      send.disabled = false;
      log.scrollTop = log.scrollHeight;
    }
  };
  const form = h('form', { class: 'assist-form', onsubmit: (e) => { e.preventDefault(); ask(q.value); } }, q, send);
  const chips = h('div', { class: 'tags' }, EXAMPLES.map(x => h('button', { class: 'tag', type: 'button', onclick: () => ask(x) }, x)));
  const panel = h('aside', { class: 'assist', id: 'assist', 'aria-label': 'AI 도우미', hidden: true },
    h('div', { class: 'assist-h' }, h('b', null, icon('ai'), ' AI 도우미'),
      h('button', { class: 'btn ghost icon', type: 'button', 'aria-label': 'AI 도우미 닫기', onclick: () => setOpen(false) }, icon('x'))),
    log, chips, form);
  const btn = h('button', { class: 'btn assist-btn', type: 'button', 'aria-controls': 'assist', 'aria-expanded': 'false', onclick: () => setOpen(panel.hidden) },
    icon('ai'), h('span', null, 'AI 도우미'));
  function setOpen(open) {
    panel.hidden = !open;
    app.classList.toggle('assist-open', open);
    btn.setAttribute('aria-expanded', String(open));
    if (open) q.focus(); else btn.focus();
  }
  panel.addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.stopPropagation(); setOpen(false); } });
  return { btn, panel };
}
