"""'AI 모델 준비·선택' dialog: see which models are on this PC, get one, pick one."""
import streamlit as st

import model_store

STATE = {'ready': '이 PC에 있음 · 무결성 확인됨', 'missing': '아직 없음', 'mismatch': '파일이 공식 모델과 다름 · 사용 안 함',
         'downloading': '받는 중', 'unverified': '직접 넣은 파일 · 검증되지 않은 모델'}


def _gb(n):
    return f'{n / 1e9:.1f}GB'


@st.fragment(run_every=1.0)
def _progress(key):
    job = model_store.job_status(key)
    if job.get('state') == 'running':
        total = job.get('total') or 1
        rate = job.get('done', 0) / max(1.0, __import__('time').monotonic() - job.get('started', 0))
        st.progress(min(1.0, job.get('done', 0) / total),
                    text=f'받는 중 {_gb(job.get("done", 0))} / {_gb(total)}' + (f' · 약 {rate / 1e6:.0f}MB/초' if rate > 1e5 else ''))
        if st.button('받기 멈추기', key=f'cancel_{key}'):
            model_store.cancel(key)
    elif job.get('state') == 'verifying':
        st.progress(1.0, text='받기 완료 · 공식 파일과 같은지(SHA-256) 확인하는 중…')
    elif job.get('state') in ('done', 'error', 'cancelled'):
        # Redraw the whole app (AI status, buttons); the result stays visible in the sidebar.
        st.session_state['_model_notice'] = (job['state'], job.get('message', ''))
        st.rerun()


@st.dialog('AI 모델 준비·선택', width='large')
def model_dialog():
    st.write('해빈살려의 AI는 이 PC 안에서만 동작합니다. 그러려면 AI 모델 파일(약 2.5~2.8GB) 하나가 이 PC에 있어야 합니다. '
             '모델이 없어도 문서 읽기·초안·검색·내보내기는 됩니다.')
    active_path, active_key, _ = model_store.active_model()
    if active_key == 'env':
        st.info(f'관리자 설정(BRIDGE_LOCAL_MODEL)으로 정한 모델을 쓰고 있습니다: {active_path}')
    with st.spinner('모델 파일 확인 중… (처음 한 번은 몇 초 걸립니다)'):
        items = model_store.scan()
    for item in items:
        entry = item['entry']
        with st.container(border=True):
            title = item['label'] + (' · 기본·권장' if entry and entry.get('default') else '') \
                + (' · 지금 사용 중' if item['key'] == active_key else '')
            st.markdown(f'**{title}**')
            if entry:
                st.caption(f'{entry["filename"]} · {_gb(entry["size"])} · 라이선스: {entry.get("license", "")} · {entry.get("note", "")}')
            else:
                st.caption(f'{item["path"]} · 해빈살려에서 검증하지 않은 모델입니다. 답변 품질과 출처 표시를 직접 확인하세요.')
            st.write('상태: ' + STATE[item['state']])
            for bad in item.get('bad_copies', []):
                st.warning(f'공식 모델과 다른(손상되었거나 다른 버전) 파일이 있어 쓰지 않습니다: {bad} — 지우거나 공식 파일로 바꿔 주세요.')
            job = model_store.job_status(item['key'])
            if job.get('state') in ('error', 'cancelled', 'done') and job.get('message'):
                (st.success if job['state'] == 'done' else st.warning)(job['message'])
            if item['state'] == 'downloading':
                _progress(item['key'])
            if item['state'] in ('ready', 'unverified') and item['key'] != active_key and active_key != 'env':
                if st.button('이 모델 사용하기', key=f'use_{item["key"]}', type='primary' if entry and entry.get('default') else 'secondary'):
                    model_store.select(item['key'])
                    from local_ai import release_model
                    release_model()                 # the next question starts the engine with the new model
                    st.rerun()
            if item['state'] in ('missing', 'mismatch'):
                agreed = True
                if entry and not entry.get('default') and entry.get('license_url'):
                    agreed = st.checkbox(f'{entry["license"]}({entry["license_url"]})를 확인했으며 동의합니다.', key=f'license_{item["key"]}')
                if st.button(f'인터넷에서 받기 ({_gb(entry["size"])})', key=f'get_{item["key"]}', disabled=not agreed):
                    model_store.start_download(item['key'])
                    st.rerun(scope='fragment')            # keep the dialog open to show progress
                st.caption(f'받는 곳(고정 주소, 받은 뒤 SHA-256 확인): {entry["url"]}')
    with st.expander('인터넷이 안 되는 PC(폐쇄망) · USB로 넣기', expanded=not any(i['state'] == 'ready' for i in items)):
        st.markdown('1. 인터넷이 되는 PC에서 위의 **받는 곳** 주소로 모델 파일(.gguf)을 내려받습니다.\n'
                    '2. USB 등으로 옮겨 아래 **models 폴더**에 넣습니다(파일 이름 그대로).\n'
                    '3. **다시 확인**을 누르면 공식 파일과 같은지(SHA-256) 확인한 뒤 바로 쓸 수 있습니다.')
        st.code(str(model_store.app_models_dir()), language='text')
        a, b = st.columns(2)
        if a.button('models 폴더 열기', width='stretch'):
            if not model_store.open_folder(model_store.app_models_dir()):
                st.info('위 경로를 파일 탐색기에서 열어 주세요.')
        if b.button('다시 확인', width='stretch'):
            st.rerun(scope='fragment')
    st.caption('해빈살려는 이 창에서 ‘받기’를 누를 때만 인터넷을 씁니다. 문서 내용은 어디로도 보내지 않습니다.')


def model_button(ready):
    notice = st.session_state.pop('_model_notice', None)
    if notice and notice[1]:
        (st.success if notice[0] == 'done' else st.warning)(notice[1])
    label = 'AI 모델 준비·선택' if ready else 'AI 모델 준비하기 · 필요'
    if st.button(label, key='open_model_dialog', width='stretch', type='secondary' if ready else 'primary',
                 help='기본 Gemma 4 E2B, 선택 HyperCLOVA X SEED 1.5B·EXAONE 4.0 1.2B. 인터넷으로 받거나 USB로 넣을 수 있어요.'):
        model_dialog()
