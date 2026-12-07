import { h, icon, api, state, toast, button, dialog, confirmDlg, pageHead, go, imgEl, setDirty, empty } from './core.js';
import { fieldInputs, shareEditor } from './detail.js';

const ST = { queued: ['대기', ''], uploading: ['업로드 중', 'blue'], ready: ['검토 대기', 'amber'], ocr: ['OCR 처리 중', 'blue'], reviewed: ['인식 완료', 'blue'], saved: ['저장 완료', 'green'], error: ['오류', 'red'], skipped: ['등록 안 함', ''] };
let seq = 0;

export async function registerPage(el) {
  const engines = await api('/ocr/engines');
  const items = [];
  let cur = null;
  const sent = new Set();
  const queueEl = h('div', { class: 'queue', role: 'list', 'aria-label': '등록 대기 목록' });
  const review = h('div');
  const fileIn = h('input', { type: 'file', multiple: true, accept: 'image/jpeg,image/png,image/webp,application/pdf,.jpg,.jpeg,.png,.webp,.pdf', hidden: true, id: 'filein' });
  const camIn = h('input', { type: 'file', accept: 'image/*', capture: 'environment', hidden: true, id: 'camin' });
  const drop = h('div', { class: 'drop', tabindex: '0', role: 'button', 'aria-label': '명함 파일 끌어다 놓기 또는 선택' },
    icon('upload'), h('h2', null, '명함 이미지를 끌어다 놓거나 선택하세요'),
    h('p', { class: 'muted small' }, 'JPG·PNG·WebP·PDF(최대 10쪽) · 여러 장 일괄 등록 가능 · 파일당 최대 12MB · 스캐너로 만든 이미지·PDF도 그대로 등록됩니다'),
    h('div', { class: 'row center' }, button('파일 선택', () => fileIn.click(), { cls: 'primary', ico: 'upload' }), button('카메라 촬영', () => camIn.click(), { ico: 'camera' }),
      button('직접 입력', () => { const it = newItem(null); it.status = 'ready'; select(it); }, { ico: 'edit' })));
  drop.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); fileIn.click(); } });
  for (const ev of ['dragenter', 'dragover']) drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add('over'); });
  for (const ev of ['dragleave', 'drop']) drop.addEventListener(ev, () => drop.classList.remove('over'));
  drop.addEventListener('drop', (e) => { e.preventDefault(); addFiles([...e.dataTransfer.files]); });
  fileIn.addEventListener('change', () => { addFiles([...fileIn.files]); fileIn.value = ''; });
  camIn.addEventListener('change', () => { addFiles([...camIn.files]); camIn.value = ''; });

  const ocrBadge = engines.default ? h('span', { class: 'badge green' }, `OCR: ${engines.engines.find(e => e.id === engines.default)?.name}`) : h('span', { class: 'badge red' }, 'OCR 사용 불가 · 직접 입력');
  const llmBadge = engines.llm.configured ? h('span', { class: 'badge green' }, '내부 LLM 구조화 사용') : h('span', { class: 'badge amber' }, '내부 LLM 미연동 · 규칙 기반 추출');
  el.replaceChildren(pageHead('AI 명함 등록', '촬영·스캔 → 이미지 보정 → 로컬 OCR → 항목 추출 → 중복·변경 확인 → 검토·승인 → 저장', ocrBadge, llmBadge),
    !location.protocol.startsWith('https') && !['127.0.0.1', 'localhost'].includes(location.hostname) ? h('div', { class: 'alert warn' }, '브라우저 정책상 카메라 촬영은 HTTPS 또는 로컬 주소에서만 동작합니다. 카메라가 열리지 않으면 사진을 찍은 뒤 파일 선택으로 등록하세요.') : null,
    drop, fileIn, camIn, h('div', { class: 'mt' }), queueEl, review);
  renderQueue();
  review.replaceChildren(h('section', { class: 'panel mt' }, empty('등록할 명함을 추가하세요', '샘플: 프로젝트 폴더 samples/cards 의 가상 명함 이미지를 사용할 수 있습니다.')));

  function newItem(file) {
    const it = { key: ++seq, file, name: file ? file.name : '직접 입력', status: 'queued', image: null, back: null, ocr: null, fields: {}, evidence: {}, rev: 0, cands: null, saved: null };
    items.push(it); renderQueue(); return it;
  }
  async function addFiles(files) {
    for (const f of files) {
      const sig = `${f.name}|${f.size}|${f.lastModified}`;
      if (sent.has(sig) && !await confirmDlg('같은 파일', `${f.name} 은(는) 이번 작업에서 이미 올린 파일입니다. 다시 올릴까요? (중복 등록 여부는 저장 전 자동 확인됩니다)`, { okLabel: '다시 올리기' })) continue;
      sent.add(sig);
      const it = newItem(f);
      await upload(it);
    }
    const first = items.find(i => i.status === 'ready');
    if (first && (!cur || cur.status === 'saved')) select(first);
  }
  async function upload(it) {
    it.status = 'uploading'; renderQueue();
    try {
      const fd = new FormData(); fd.append('file', it.file);
      const r = await api('/images', { method: 'POST', body: fd });
      it.image = r.images[0]; it.status = 'ready';
      r.images.slice(1).forEach((img, i) => { const x = newItem(null); x.name = `${it.name} (${i + 2}쪽)`; x.image = img; x.status = 'ready'; });
      if (r.images.length > 1) toast(`PDF ${r.images.length}쪽을 각각의 명함으로 추가했습니다`, 'ok');
    } catch (e) { it.status = 'error'; it.error = e.message; toast(`${it.name}: ${e.message}`, 'err'); }
    renderQueue();
    if (cur === it) renderReview();
  }
  function renderQueue() {
    queueEl.replaceChildren(...items.map(it => {
      const b = h('button', { class: 'qitem', type: 'button', role: 'listitem', 'aria-current': String(it === cur), onclick: () => select(it) },
        it.image ? imgEl(it.image.id, it.name, it.rev) : h('div', { class: 'cardimg' }, h('span', { class: 'small muted' }, it.status === 'error' ? '업로드 실패' : '이미지 없음')),
        h('div', { class: 'st' }, h('span', { class: 'small' }, it.name.slice(0, 16)), h('span', { class: 'badge ' + ST[it.status][1] }, ST[it.status][0])));
      return b;
    }));
    const pending = items.filter(i => ['ready', 'reviewed'].includes(i.status)).length;
    setDirty(pending > 0);
  }
  function select(it) { cur = it; renderQueue(); renderReview(); }

  function renderReview() {
    const it = cur;
    if (it.status === 'uploading' || it.status === 'queued') {
      review.replaceChildren(h('section', { class: 'panel mt' }, h('div', { class: 'panel-b' }, h('p', { 'aria-live': 'polite' }, `${it.name} 업로드·이미지 보정 중…`))));
      return;
    }
    if (it.status === 'error') {
      review.replaceChildren(h('section', { class: 'panel mt' }, h('div', { class: 'panel-b stack' }, h('div', { class: 'alert err' }, `업로드 실패: ${it.error}`),
        h('div', { class: 'row' }, it.file ? button('다시 시도', async () => { await upload(it); if (it.status === 'ready') renderReview(); }, { cls: 'primary' }) : null,
          button('목록에서 제거', () => { items.splice(items.indexOf(it), 1); cur = null; renderQueue(); review.replaceChildren(); })))));
      return;
    }
    if (it.status === 'saved') {
      review.replaceChildren(h('section', { class: 'panel mt' }, h('div', { class: 'panel-b stack' }, h('div', { class: 'alert ok' }, `저장 완료 · ${it.saved.message}`),
        h('div', { class: 'row' }, h('a', { class: 'btn primary', href: '#/card/' + it.saved.id }, '저장된 명함 보기'), nextBtn()))));
      return;
    }
    const { grid, inputs, read } = fieldInputs(it.fields);
    for (const [k, inp] of Object.entries(inputs)) {
      const ev = it.evidence[k];
      if (ev) {
        const lab = inp.closest('label') || inp.parentElement;
        const conf = ev.confidence;
        const tag = h('span', { class: 'evi' + (conf !== null && conf !== undefined && conf < 0.85 ? ' low' : ''), title: `근거: "${ev.source}"` },
          ev.method === 'llm' ? '내부 LLM 추출' : `OCR ${conf !== null && conf !== undefined ? Math.round(conf * 100) + '%' : '신뢰도 미제공'}`);
        lab.firstChild.append(tag);
      }
    }
    // 입력 위치는 필드 라벨 내부에서 생성되므로 이벤트로 상태 동기화
    grid.addEventListener('input', () => { it.fields = read(); it.cands = null; candBox.replaceChildren(h('p', { class: 'small muted' }, '내용이 바뀌었습니다. 저장 시 중복 여부를 다시 확인합니다.')); });
    const tags = h('input', { placeholder: '예: AI, 공동연구 (쉼표로 구분)', 'aria-label': '업무 태그', value: it.tags || '' });
    tags.addEventListener('input', () => { it.tags = tags.value; });
    const memo = h('textarea', { 'aria-label': '개인 메모' }); memo.value = it.memo || ''; memo.addEventListener('input', () => { it.memo = memo.value; });
    const share = shareEditor({ visibility: 'PRIVATE' }, state.me.org_share_allowed);
    const candBox = h('div', { class: 'stack', 'aria-live': 'polite' });

    // 이미지 영역
    const stageImg = it.image ? imgEl(it.image.id, '보정된 명함 이미지', it.rev) : null;
    const stage = it.image ? h('div', { class: 'imgstage' }, stageImg) : h('div', { class: 'cardimg' }, h('span', { class: 'muted' }, '직접 입력 — 이미지 없이 등록'));
    let cropMode = false, start = null, rect = null, crop = null;
    const rectEl = h('div', { class: 'croprect', hidden: true });
    if (it.image) {
      stage.append(rectEl);
      stage.addEventListener('pointerdown', (e) => { if (!cropMode) return; const r = stage.getBoundingClientRect(); start = [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height]; stage.setPointerCapture(e.pointerId); });
      stage.addEventListener('pointermove', (e) => { if (!cropMode || !start) return; const r = stage.getBoundingClientRect(); const p = [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height];
        rect = [Math.min(start[0], p[0]), Math.min(start[1], p[1]), Math.abs(p[0] - start[0]), Math.abs(p[1] - start[1])];
        Object.assign(rectEl.style, { left: rect[0] * 100 + '%', top: rect[1] * 100 + '%', width: rect[2] * 100 + '%', height: rect[3] * 100 + '%' }); rectEl.hidden = false; });
      stage.addEventListener('pointerup', () => { start = null; });
    }
    let rotation = it.rotation || 0;
    const transform = async (body) => {
      const r = await api(`/images/${it.image.id}/transform`, { method: 'POST', body });
      it.image.quality = r.quality; it.rev = r.rev; renderQueue(); renderReview();
    };
    const q = it.image?.quality;
    const imgTools = it.image ? h('div', { class: 'row' },
      button('', () => { rotation = (rotation + 270) % 360; it.rotation = rotation; return transform({ rotate: rotation, auto: false, crop: it.crop || null }); }, { cls: 'sm icon', ico: 'rot', title: '왼쪽으로 90° 회전' }),
      button('', () => { rotation = (rotation + 90) % 360; it.rotation = rotation; return transform({ rotate: rotation, auto: false, crop: it.crop || null }); }, { cls: 'sm', ico: 'rot', title: '오른쪽으로 90° 회전' }),
      button('자동 보정 다시 적용', () => { it.rotation = 0; it.crop = null; return transform({ rotate: 0, auto: true }); }, { cls: 'sm' }),
      button('수동 크롭', (e) => {
        if (!cropMode) { cropMode = true; stage.style.cursor = 'crosshair'; toast('이미지에서 명함 영역을 드래그한 뒤 [크롭 적용]을 누르세요'); e.target.closest('button').lastChild.textContent = '크롭 적용'; return; }
        if (!rect || rect[2] < 0.05 || rect[3] < 0.05) throw new Error('크롭할 영역을 드래그하세요');
        crop = rect; it.crop = crop; return transform({ rotate: 0, auto: false, crop });
      }, { cls: 'sm', ico: 'crop' }),
      button('확대', () => dialog('명함 이미지 확대', h('div', { class: 'lightbox' }, imgEl(it.image.id, '명함 확대', it.rev)), { wide: true }), { cls: 'sm' })) : null;

    // 뒷면
    const others = items.filter(x => x !== it && x.image && x.status !== 'saved');
    const backSel = h('select', { 'aria-label': '뒷면 이미지 지정' }, h('option', { value: '' }, '뒷면 없음'), others.map(x => h('option', { value: x.key, selected: it.back?.key === x.key }, `뒷면으로: ${x.name}`)));
    backSel.addEventListener('change', () => { const x = items.find(y => String(y.key) === backSel.value); it.back = x || null; });

    // OCR
    const engSel = h('select', { 'aria-label': 'OCR 엔진 선택' }, engines.engines.map(e => h('option', { value: e.id, disabled: !e.available, selected: e.id === engines.default }, `${e.name}${e.available ? '' : ' (사용 불가)'}`)));
    const ocrStatus = h('div', { class: 'small', 'aria-live': 'polite' });
    const runOcr = async () => {
      it.status = 'ocr'; renderQueue(); ocrStatus.textContent = 'OCR 처리 중… (첫 실행 시 모델 적재로 수 초 소요)';
      try {
        const r = await api(`/images/${it.image.id}/ocr`, { method: 'POST', body: { engine: engSel.value } });
        let fields = { ...r.fields }, evidence = { ...r.evidence };
        if (it.back?.image) { // 뒷면: 앞면에 없는 항목만 보충
          const b = await api(`/images/${it.back.image.id}/ocr`, { method: 'POST', body: { engine: engSel.value } });
          for (const [k, v] of Object.entries(b.fields)) if (!fields[k]) { fields[k] = v; evidence[k] = { ...b.evidence[k], source: '(뒷면) ' + b.evidence[k].source }; }
          r.lines = r.lines.concat([{ text: '── 뒷면 ──', confidence: null }], b.lines);
        }
        it.ocr = r; it.fields = { ...it.fields, ...fields }; it.evidence = evidence; it.status = 'reviewed';
        it.cands = null; it.autoCheck = true;
        renderQueue(); renderReview();  // 새 화면이 자동으로 중복 확인을 수행
        toast(`인식 완료 (${r.duration_ms}ms). 추출 결과를 원본과 비교해 확인하세요`, 'ok');
      } catch (e) { it.status = 'ready'; renderQueue(); ocrStatus.replaceChildren(h('span', { class: 'badge red' }, 'OCR 실패'), ' ', e.message, ' — 다시 시도하거나 직접 입력하세요'); throw e; }
    };
    const ocrBtn = it.image ? button(it.ocr ? 'OCR 다시 실행' : 'OCR 인식 실행', runOcr, { cls: it.ocr ? '' : 'primary', ico: 'scan' }) : null;
    if (!engines.default && ocrBtn) ocrBtn.disabled = true;
    const lines = it.ocr ? h('div', null, h('div', { class: 'row between' }, h('h3', null, 'OCR 원문'), h('span', { class: 'small muted' }, `${it.ocr.engine} · ${it.ocr.duration_ms}ms · LLM: ${it.ocr.llm_status}`)),
      h('div', { class: 'ocrlines' }, it.ocr.lines.map(l => h('div', null, h('span', null, l.text), h('span', { class: 'small muted' }, l.confidence === null ? '' : `${Math.round(l.confidence * 100)}%`)))),
      it.ocr.confidence_note ? h('p', { class: 'small muted' }, it.ocr.confidence_note) : null) : null;

    // 중복 확인
    let decision = { decision: 'NEW', target: null };
    async function checkDup() {
      const f = read();
      if (!f.name) { candBox.replaceChildren(h('p', { class: 'small muted' }, '이름을 입력하면 중복 여부를 확인합니다.')); return; }
      candBox.replaceChildren(h('p', { class: 'small muted' }, '중복·동일 인물 확인 중…'));
      const r = await api('/duplicates/check', { method: 'POST', body: { fields: f, image_ids: [it.image?.id, it.back?.image?.id].filter(Boolean) } });
      it.cands = r.candidates; renderCands();
    }
    function renderCands() {
      const cands = it.cands || [];
      decision = { decision: 'NEW', target: null };
      if (!cands.length) { candBox.replaceChildren(h('div', { class: 'alert ok' }, '조회 가능한 명함 중 중복·동일 인물 후보가 없습니다. 신규 인물로 등록됩니다.')); return; }
      const name = 'dec' + it.key;
      const opt = (val, label, target, checked) => h('label', { class: 'check' }, h('input', { type: 'radio', name, checked, onchange: () => { decision = { decision: val, target }; } }), label);
      const top = cands[0];
      if (top.classification === 'EXACT_DUPLICATE' || top.classification === 'SAME_PERSON_SAME_INFO') decision = { decision: 'SKIP', target: top.contact_id };
      else if (top.can_edit && ['SAME_PERSON_CHANGED', 'AFFILIATION_CHANGED'].includes(top.classification)) decision = { decision: 'NEW_VERSION', target: top.contact_id };
      candBox.replaceChildren(h('div', { class: 'alert warn' }, `중복·동일 인물 후보 ${cands.length}건이 있습니다. 비교 후 처리 방법을 선택하세요.`),
        ...cands.map((c, i) => h('div', { class: 'cand' + (i === 0 ? ' top' : '') },
          h('div', { class: 'row between' }, h('div', null, h('span', { class: 'badge amber' }, c.label), ' ', h('b', null, c.name), ' ', h('span', { class: 'muted small' }, [c.company, c.department, c.position].filter(Boolean).join(' · '))),
            h('a', { class: 'small', href: '#/card/' + c.contact_id, target: '_blank', rel: 'noopener' }, c.owned ? '내 명함 열기' : `${c.owner_name}님 공유 명함`)),
          h('div', { class: 'small muted' }, '판단 근거: ', c.reasons.join(', ')),
          c.diffs.length ? h('table', { class: 'tbl' }, h('thead', null, h('tr', null, h('th', null, '항목'), h('th', null, '기존'), h('th', null, '신규'))),
            h('tbody', null, c.diffs.map(d => h('tr', { class: 'changed' }, h('td', null, d.label), h('td', { class: 'diff-old' }, d.old || '(없음)'), h('td', { class: 'diff-new' }, d.new))))) : h('p', { class: 'small' }, '비교 가능한 항목이 모두 같습니다.'),
          h('div', { class: 'row' },
            c.can_edit ? opt('NEW_VERSION', '이 명함의 새 버전으로 등록(변경 이력 기록)', c.contact_id, decision.decision === 'NEW_VERSION' && decision.target === c.contact_id) : null,
            !c.owned ? opt('LINK_PERSON', '같은 인물로 연결해 내 명함으로 등록', c.contact_id, false) : null,
            i === 0 ? opt('SKIP', '등록하지 않음(기존 명함 유지)', c.contact_id, decision.decision === 'SKIP') : null))),
        h('div', { class: 'row' }, opt('NEW', '신규 등록(중복 검토 대기열에 추가)', null, decision.decision === 'NEW'), opt('SEPARATE', '다른 인물로 등록(동명이인 등)', null, false)));
    }
    if (it.cands) renderCands(); else candBox.replaceChildren(h('p', { class: 'small muted' }, '저장 전에 중복·동일 인물 여부를 자동 확인합니다.'));

    const save = button('검토 완료 · 저장', async () => {
      const f = read();
      if (!f.name) { inputs.name.focus(); throw new Error('이름은 필수입니다'); }
      if (!it.cands) { await checkDup(); if (it.cands.length) { toast('중복 후보가 있습니다. 처리 방법을 선택한 뒤 다시 저장하세요', 'err'); return; } }
      if (decision.decision === 'SKIP') {
        it.status = 'skipped'; renderQueue(); toast('기존 명함을 유지하고 등록하지 않았습니다', 'ok'); const n = items.find(x => ['ready', 'reviewed'].includes(x.status)); if (n) select(n); else review.replaceChildren(); return;
      }
      const sh = share.read();
      const body = { fields: f, tags: (it.tags || '').split(',').map(x => x.trim()).filter(Boolean), memo: it.memo || '', front_image_id: it.image?.id || null,
        back_image_id: it.back?.image?.id || null, source: it.ocr ? 'OCR' : 'MANUAL', decision: decision.decision, target_contact_id: decision.target, share: decision.decision === 'NEW_VERSION' ? null : sh };
      const r = await api('/contacts', { method: 'POST', body });
      it.status = 'saved';
      it.saved = { id: r.id, message: decision.decision === 'NEW_VERSION' ? `기존 명함 v${r.version_no}로 갱신 (변경 ${r.changed.length}개 항목)` : (r.duplicates_queued ? `신규 등록 · 중복 검토 대기 ${r.duplicates_queued}건` : '신규 명함 등록') };
      if (it.back) { it.back.status = 'saved'; it.back.saved = { id: r.id, message: '앞면 명함의 뒷면으로 저장됨' }; }
      renderQueue(); renderReview(); toast('저장되었습니다', 'ok'); window.dispatchEvent(new Event('wc:counts'));
    }, { cls: 'primary' });

    review.replaceChildren(h('div', { class: 'review mt' },
      h('div', { class: 'stack' },
        h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '원본 이미지 · 보정'), imgTools), h('div', { class: 'panel-b stack' }, stage,
          q ? h('div', { class: 'steps' }, q.steps.map(x => h('span', { class: 'badge' }, x))) : null,
          q?.warnings?.length ? h('div', { class: 'alert warn' }, h('b', null, '저화질 경고 '), q.warnings.join(' · ')) : null,
          q ? h('p', { class: 'small muted' }, `${q.width}×${q.height}px · 선명도 ${q.sharpness} · 밝기 ${q.brightness}`) : null,
          it.image ? h('label', { class: 'field' }, '양면 명함', backSel) : null)),
        it.image ? h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, 'OCR 문자 인식'), h('div', { class: 'row' }, engSel, ocrBtn)), h('div', { class: 'panel-b stack' }, ocrStatus, lines || h('p', { class: 'small muted' }, '로컬 OCR 엔진으로 인식합니다. 이미지는 외부로 전송되지 않습니다.'))) : null),
      h('div', { class: 'stack' },
        h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '추출 결과 검토·수정'), h('span', { class: 'small muted' }, '인식하지 못한 항목은 비어 있습니다')), h('div', { class: 'panel-b stack' }, grid,
          h('label', { class: 'field' }, '업무 태그', tags), h('label', { class: 'field' }, '개인 메모 (나만 보기)', memo))),
        h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '중복·동일 인물 확인'), button('지금 확인', checkDup, { cls: 'sm' })), h('div', { class: 'panel-b' }, candBox)),
        h('details', { class: 'panel' }, h('summary', { class: 'panel-h' }, h('h2', null, '공유 설정 (기본: 개인 비공개)')), h('div', { class: 'panel-b' }, share.el)),
        h('div', { class: 'row end' }, button('이 명함 건너뛰기', () => { it.status = 'skipped'; renderQueue(); const n = items.find(x => ['ready', 'reviewed'].includes(x.status)); if (n) select(n); else review.replaceChildren(); }), save))));
    if (it.autoCheck) { it.autoCheck = false; checkDup().catch(e => toast(e.message, 'err')); }
  }
  function nextBtn() {
    const n = items.find(x => ['ready', 'reviewed'].includes(x.status));
    return n ? button(`다음 명함 검토 (${n.name})`, () => select(n)) : h('a', { class: 'btn', href: '#/mine' }, '내 명함으로');
  }
}
