import { h, icon, api, state, toast, button, dialog, confirmDlg, fmt, fmtD, visBadge, VIS, FIELDS, SHARE_GROUPS, empty, pageHead, go, imgEl, setDirty } from './core.js';
import { orgLine } from './pages.js';

export async function detailPage(el, { id }) {
  const c = await api('/contacts/' + encodeURIComponent(id));
  const [versions, inters] = await Promise.all([api(`/contacts/${c.id}/versions`), api(`/contacts/${c.id}/interactions`)]);
  const f = c.fields;
  const reload = () => detailPage(el, { id });

  // 이미지
  let side = 'front';
  const imgBox = h('button', { class: 'cardimg', type: 'button', 'aria-label': '명함 이미지 확대' });
  const showImg = () => {
    const iid = side === 'front' ? c.front_image_id : c.back_image_id;
    imgBox.replaceChildren(iid ? imgEl(iid, `${f.name} 명함 ${side === 'front' ? '앞면' : '뒷면'}`) : h('span', { class: 'muted small' }, c.owned || c.shared_groups?.includes('image') ? '등록된 이미지가 없습니다' : '원본 이미지는 공유되지 않았습니다'));
    imgBox.disabled = !iid;
    imgBox.onclick = () => iid && dialog('명함 이미지', h('div', { class: 'lightbox stack' }, imgEl(iid, `${f.name} 명함 확대`),
      c.owned ? h('a', { class: 'btn sm', href: `/api/images/${iid}?variant=original`, download: 'card.jpg' }, '보정 전 원본 내려받기') : null), { wide: true });
  };
  const sideSeg = h('div', { class: 'seg', role: 'group', 'aria-label': '앞면·뒷면' },
    ['front', 'back'].map(sd => h('button', { type: 'button', 'aria-pressed': String(sd === 'front'), disabled: sd === 'back' && !c.back_image_id, onclick: (e) => {
      side = sd; for (const b of sideSeg.children) b.setAttribute('aria-pressed', String(b === e.currentTarget)); showImg(); } }, sd === 'front' ? '앞면' : '뒷면')));
  showImg();

  // 필드 보기
  const kv = h('dl', { class: 'kv' });
  for (const [k, label] of FIELDS) {
    if (!(k in f)) continue;
    const v = f[k];
    if (!v && !['name', 'company', 'department', 'position', 'mobile', 'phone', 'email'].includes(k)) continue;
    let dd = v || h('span', { class: 'muted' }, '-');
    if (v && (k === 'mobile' || k === 'phone')) dd = h('a', { href: 'tel:' + v.replace(/[^\d+]/g, '') }, icon('phone'), ' ', v);
    if (v && k === 'email') dd = h('a', { href: 'mailto:' + v }, icon('mail'), ' ', v);
    kv.append(h('dt', null, label), h('dd', null, dd));
  }
  const hidden = !c.owned ? FIELDS.filter(([k]) => !(k in f)).map(([, l]) => l) : [];

  // 액션
  const fav = button(c.favorite ? '즐겨찾기 해제' : '즐겨찾기', async () => { await api(`/contacts/${c.id}/favorite`, { method: 'POST', body: { on: !c.favorite } }); reload(); }, { ico: 'star' });
  const actions = [fav];
  if (c.can_edit) actions.push(button('수정', () => editDialog(c, reload), { ico: 'edit' }));
  if (c.owned) actions.push(button('공유 설정', () => shareDialog(c, reload), { ico: 'share', cls: 'primary' }));
  if (!c.owned) actions.push(button('내 명함함에 추가', async () => { const r = await api(`/contacts/${c.id}/copy`, { method: 'POST' }); toast('내 명함함에 추가했습니다', 'ok'); go('#/card/' + r.id); }));
  if (c.owned) actions.push(button('삭제', async () => {
    if (!await confirmDlg('명함 삭제', `${f.name} 명함과 모든 버전·변경 이력·접촉 이력·이미지 파일을 영구 삭제(파기)합니다. 되돌릴 수 없습니다.`, { okLabel: '영구 삭제', danger: true })) return;
    await api('/contacts/' + c.id, { method: 'DELETE' }); toast('삭제(파기)되었습니다', 'ok'); go('#/mine');
  }, { ico: 'trash', cls: 'danger' }));

  // 버전 타임라인
  const vt = h('ol', { class: 'timeline' }, versions.map(v => h('li', { class: v.current ? 'cur' : '' },
    h('div', { class: 'row between' }, h('b', null, `v${v.version_no} `, h('span', { class: 'badge' }, { CREATE: '최초 등록', UPDATE: '정보 수정', NEW_CARD: '새 명함 등록', MERGE: '병합', MERGE_UNDO: '병합 취소', RESTORE: '이전 버전 복원', HANDOVER: '인수인계' }[v.change_type] || v.change_type), v.current ? h('span', { class: 'badge green' }, '현재') : null),
      c.owned && !v.current ? button('이 버전으로 복원', async () => { if (await confirmDlg('이전 버전 복원', `v${v.version_no}의 내용으로 새 버전을 만듭니다.`, { okLabel: '복원' })) { await api(`/contacts/${c.id}/restore/${v.version_no}`, { method: 'POST' }); toast('복원했습니다', 'ok'); reload(); } }, { cls: 'sm ghost' }) : null),
    h('div', { class: 'small muted' }, `${fmt(v.created_at)} · ${v.created_by}`),
    v.changes.length ? h('ul', { class: 'small' }, v.changes.map(ch => h('li', null, `${ch.label}: `, h('span', { class: 'diff-old' }, ch.old || '(없음)'), ' → ', h('span', { class: 'diff-new' }, ch.new || '(없음)'))))
      : h('div', { class: 'small' }, orgLine(v.fields)))));

  // 접촉 이력
  const canAdd = c.owned || c.can_edit;
  const iform = canAdd ? interactionForm(c, reload) : null;
  const ilist = inters.length ? h('div', { class: 'stack' }, inters.map(i => h('div', { class: 'cand' },
    h('div', { class: 'row between' }, h('b', null, `${i.met_on} · ${i.kind}${i.project ? ' · ' + i.project : ''}`),
      h('div', { class: 'row' }, i.visibility === 'SHARED' ? h('span', { class: 'badge blue' }, '공유') : h('span', { class: 'badge' }, '비공개'),
        i.mine ? button('', async () => { if (await confirmDlg('접촉 이력 삭제', '이 기록을 삭제할까요?', { danger: true, okLabel: '삭제' })) { await api('/interactions/' + i.id, { method: 'DELETE' }); reload(); } }, { cls: 'sm ghost icon', ico: 'trash', title: '삭제' }) : null)),
    h('p', null, i.content), i.follow_up ? h('p', { class: 'small' }, '후속 조치: ', i.follow_up) : null,
    h('div', { class: 'small muted' }, [i.place, i.tags, `작성 ${i.author}`].filter(Boolean).join(' · ')))))
    : h('p', { class: 'muted' }, c.owned || c.shared_groups?.includes('interactions') ? '등록된 접촉 이력이 없습니다.' : '소유자가 접촉 이력을 공유하지 않았습니다.');

  el.replaceChildren(
    pageHead(f.name + (f.name_en && f.name_en !== f.name ? ` (${f.name_en})` : ''), orgLine(f), ...actions),
    h('div', { class: 'detail' },
      h('div', { class: 'stack' },
        h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '명함 이미지'), sideSeg), h('div', { class: 'panel-b' }, imgBox)),
        h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '공유·관리 정보')), h('div', { class: 'panel-b' },
          h('dl', { class: 'kv' }, h('dt', null, '공유 범위'), h('dd', null, visBadge(c.visibility)),
            c.share_reason ? [h('dt', null, '공유 목적'), h('dd', null, c.share_reason)] : null,
            c.owned && c.legal_basis ? [h('dt', null, '처리 근거'), h('dd', null, c.legal_basis)] : null,
            c.selected?.length ? [h('dt', null, '지정 사용자'), h('dd', null, c.selected.map(s => s.display_name + (s.can_edit ? '(편집)' : '')).join(', '))] : null,
            h('dt', null, '등록자'), h('dd', null, `${c.owner.name} · ${c.owner.department}`), h('dt', null, '등록일'), h('dd', null, fmt(c.created_at)),
            h('dt', null, '최종 수정'), h('dd', null, fmt(c.updated_at)), h('dt', null, '현재 버전'), h('dd', null, `v${c.version_no}`),
            c.person_contacts > 1 ? [h('dt', null, '동일 인물'), h('dd', null, h('a', { href: '#/person/' + c.person_id }, `연결된 명함 ${c.person_contacts}건 보기`))] : null)))),
      h('div', { class: 'stack' },
        h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '명함 정보'), c.owned ? h('span', { class: 'badge' }, '내 명함') : h('span', { class: 'badge blue' }, '공유받은 명함')),
          h('div', { class: 'panel-b stack' }, kv,
            c.tags.length ? h('div', { class: 'tags' }, c.tags.map(t => h('a', { class: 'tag', href: '#/search?tag=' + encodeURIComponent(t) }, '#' + t))) : null,
            hidden.length ? h('p', { class: 'small muted' }, `소유자가 공유하지 않은 항목: ${hidden.join(', ')}`) : null,
            c.work_memo ? h('div', null, h('h3', null, '업무 메모'), h('p', null, c.work_memo)) : null,
            c.owned && c.memo ? h('div', null, h('h3', null, '개인 메모 (나만 보기)'), h('p', null, c.memo)) : null)),
        h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '변경 이력 타임라인'), h('span', { class: 'small muted' }, `${versions.length}개 버전`)), h('div', { class: 'panel-b' }, vt)),
        h('section', { class: 'panel' }, h('div', { class: 'panel-h' }, h('h2', null, '업무 접촉 이력')), h('div', { class: 'panel-b stack' }, iform, ilist)))));
}

function interactionForm(c, reload) {
  const met = h('input', { type: 'date', value: new Date().toISOString().slice(0, 10), required: true });
  const kind = h('select', null, ['회의', '업무협의', '현장방문', '화상회의', '세미나', '전화', '기타'].map(x => h('option', null, x)));
  const place = h('input', { maxlength: 200 }), project = h('input', { maxlength: 200 }), content = h('textarea', { required: true, maxlength: 5000 }),
    follow = h('input', { maxlength: 2000 }), tags = h('input', { maxlength: 300, placeholder: '쉼표로 구분' });
  const vis = h('select', null, h('option', { value: 'PRIVATE' }, '비공개(나만)'), h('option', { value: 'SHARED' }, '공유(명함 공유 대상 중 접촉 이력 허용 시)'));
  const form = h('details', null, h('summary', { class: 'btn sm' }, '+ 접촉 이력 등록'), h('div', { class: 'form-grid mt' },
    h('label', { class: 'field' }, h('span', { class: 'req' }, '만남 일자'), met), h('label', { class: 'field' }, '업무협의 유형', kind),
    h('label', { class: 'field' }, '장소', place), h('label', { class: 'field' }, '관련 사업·프로젝트', project),
    h('label', { class: 'field full' }, h('span', { class: 'req' }, '협의 내용'), content), h('label', { class: 'field' }, '후속 조치', follow),
    h('label', { class: 'field' }, '태그', tags), h('label', { class: 'field' }, '공개 범위', vis),
    h('div', { class: 'row end full' }, button('기록 저장', async () => {
      if (!content.value.trim()) throw new Error('협의 내용을 입력하세요');
      await api(`/contacts/${c.id}/interactions`, { method: 'POST', body: { met_on: met.value, kind: kind.value, place: place.value, project: project.value, content: content.value, follow_up: follow.value, tags: tags.value, visibility: vis.value } });
      toast('접촉 이력을 저장했습니다', 'ok'); reload();
    }, { cls: 'primary' }))));
  return form;
}

export function fieldInputs(values = {}, editable = null) {
  const inputs = {};
  const grid = h('div', { class: 'form-grid' });
  for (const [k, label, req, full] of FIELDS) {
    const inp = h(k === 'address' || k === 'expertise' ? 'textarea' : 'input', { id: 'f_' + k, maxlength: 500, value: values[k] || '', required: !!req, disabled: editable ? !editable.includes(k) : false,
      type: k === 'email' ? 'email' : (k.includes('phone') || k === 'mobile' || k === 'fax') ? 'tel' : null });
    if (inp.tagName === 'TEXTAREA') inp.value = values[k] || '';
    inputs[k] = inp;
    grid.append(h('label', { class: 'field' + (full ? ' full' : ''), for: 'f_' + k }, h('span', { class: req ? 'req' : '' }, label), inp));
  }
  return { grid, inputs, read: () => Object.fromEntries(Object.entries(inputs).map(([k, i]) => [k, i.value.trim()])) };
}

function editDialog(c, reload) {
  const editable = c.owned ? null : Object.keys(c.fields);
  const { grid, inputs, read } = fieldInputs(c.fields, editable);
  const tags = h('input', { value: c.tags.join(', '), 'aria-label': '업무 태그' });
  const memo = h('textarea', { 'aria-label': '개인 메모' }); memo.value = c.memo || '';
  const work = h('textarea', { 'aria-label': '업무 메모' }); work.value = c.work_memo || '';
  let dirty = false;
  const save = button('저장', async () => {
    const r = await api('/contacts/' + c.id, { method: 'PUT', body: { fields: read(), tags: tags.value.split(',').map(x => x.trim()).filter(Boolean), memo: c.owned ? memo.value : null, work_memo: c.owned ? work.value : null, row_version: c.row_version } });
    dirty = false; setDirty(false); d.close();
    toast(r.changed.length ? `v${r.version_no} 저장 · 변경 ${r.changed.length}개 항목` : '변경된 명함 항목이 없습니다(메모·태그만 저장)', 'ok'); reload();
  }, { cls: 'primary' });
  const cancel = button('취소', () => d.close());
  const body = h('div', { class: 'stack' }, c.owned ? null : h('div', { class: 'alert info' }, '편집 권한으로 수정 중입니다. 공유된 항목만 수정할 수 있으며 소유자에게 알림이 전송됩니다.'),
    grid, h('label', { class: 'field' }, '업무 태그 (쉼표로 구분)', tags),
    c.owned ? h('label', { class: 'field' }, '업무 메모 (공유 설정 시 공개 가능)', work) : null, c.owned ? h('label', { class: 'field' }, '개인 메모 (나만 보기, 공유 불가)', memo) : null);
  body.addEventListener('input', () => { dirty = true; setDirty(true); });
  const d = dialog('명함 수정', body, { wide: true, actions: [cancel, save], onClose: () => setDirty(false) });
  d.addEventListener('cancel', async (e) => { if (dirty) { e.preventDefault(); if (await confirmDlg('저장하지 않은 변경사항', '변경 내용을 버리고 닫을까요?', { okLabel: '닫기' })) { dirty = false; d.close(); } } });
  cancel.onclick = async (e) => { e.preventDefault(); if (!dirty || await confirmDlg('저장하지 않은 변경사항', '변경 내용을 버리고 닫을까요?', { okLabel: '닫기' })) d.close(); };
  inputs.name.focus();
}

export function shareEditor(init = {}, orgAllowed = true) {
  const vis = h('select', { 'aria-label': '공유 범위' }, Object.entries(VIS).map(([k, [l]]) => h('option', { value: k, selected: k === (init.visibility || 'PRIVATE'), disabled: k === 'ORGANIZATION' && !orgAllowed }, l + (k === 'ORGANIZATION' && !orgAllowed ? ' (기관 정책상 비활성)' : ''))));
  const reason = h('input', { value: init.share_reason || '', maxlength: 1000, placeholder: '예: 공동연구 과제 협업을 위한 담당자 정보 공유' });
  const basis = h('input', { value: init.legal_basis || '', maxlength: 1000, placeholder: '예: 업무 수행을 위한 명함 정보 공유(기관 개인정보 처리방침 제O조)' });
  const sf = init.share_fields || { org: true, position: true, phone: true, mobile: false, email: true, image: false, tags: true, work_memo: false, interactions: false };
  const checks = Object.fromEntries(SHARE_GROUPS.map(([k]) => [k, h('input', { type: 'checkbox', checked: !!sf[k] })]));
  const selected = new Map((init.selected || []).map(s => [s.user_id, s]));
  const userBox = h('div', { class: 'stack' });
  const userSearch = h('input', { type: 'search', placeholder: '이름·아이디로 사용자 검색', 'aria-label': '공유 대상 사용자 검색' });
  const picked = h('div', { class: 'tags' });
  const renderPicked = () => picked.replaceChildren(...[...selected.values()].map(s => h('span', { class: 'badge blue' }, s.display_name, ' ',
    h('label', { class: 'check small' }, h('input', { type: 'checkbox', checked: s.can_edit, onchange: (e) => { s.can_edit = e.target.checked; } }), '편집'),
    h('button', { class: 'btn ghost sm', type: 'button', 'aria-label': `${s.display_name} 제외`, onclick: () => { selected.delete(s.user_id); renderPicked(); } }, '×'))));
  const results = h('div', { class: 'tags' });
  userSearch.addEventListener('input', async () => {
    const list = await api('/users', { query: { q: userSearch.value } });
    results.replaceChildren(...list.slice(0, 12).map(u => h('button', { class: 'tag', type: 'button', onclick: () => { selected.set(u.id, { user_id: u.id, display_name: u.display_name, can_edit: false }); renderPicked(); } }, `+ ${u.display_name} (${u.department})`)));
  });
  userBox.append(userSearch, results, picked);
  const sync = () => { userBox.hidden = !['SELECTED', 'DEPARTMENT', 'ORGANIZATION'].includes(vis.value); };
  vis.addEventListener('change', sync); sync(); renderPicked();
  const el = h('div', { class: 'stack' },
    h('div', { class: 'alert info small' }, '기본값은 개인 비공개입니다. 공유 시 공유 목적을 기록해야 하며, 개인 메모는 어떤 경우에도 공유되지 않습니다. 공유 철회(개인 비공개) 즉시 다른 사용자의 접근이 차단됩니다.'),
    h('label', { class: 'field' }, '공유 범위', vis), h('label', { class: 'field' }, '공유 목적 (공유 시 필수)', reason), h('label', { class: 'field' }, '개인정보 처리 근거', basis),
    h('fieldset', { class: 'panel panel-b' }, h('legend', { class: 'small' }, '공유할 항목 (이름은 항상 공유)'), h('div', { class: 'form-grid' }, SHARE_GROUPS.map(([k, l]) => h('label', { class: 'check' }, checks[k], l)))),
    h('div', null, h('h3', null, '지정 사용자 (지정 공유 대상 / 추가 편집 권한)'), userBox));
  return { el, read: () => ({ visibility: vis.value, share_reason: reason.value, legal_basis: basis.value, share_fields: Object.fromEntries(Object.entries(checks).map(([k, c]) => [k, c.checked])), selected: [...selected.values()].map(s => ({ user_id: s.user_id, can_edit: s.can_edit })) }) };
}

function shareDialog(c, reload) {
  const ed = shareEditor({ visibility: c.visibility, share_reason: c.share_reason, legal_basis: c.legal_basis, share_fields: c.share_fields, selected: c.selected }, state.me.org_share_allowed);
  const save = button('적용', async () => { const r = await api(`/contacts/${c.id}/share`, { method: 'PUT', body: ed.read() }); d.close(); toast(r.visibility === 'PRIVATE' ? '공유를 철회했습니다(즉시 접근 차단)' : '공유 설정을 적용했습니다', 'ok'); reload(); }, { cls: 'primary' });
  const d = dialog('공유 설정', ed.el, { wide: true, actions: [button('취소', () => d.close()), save] });
}
