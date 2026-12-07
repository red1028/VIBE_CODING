"""App-owned, authenticated loopback engine with model reuse and RAM-only prompt caching."""
from __future__ import annotations
import atexit
from http.client import HTTPException
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
from threading import Event, RLock, Thread, local
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from ai_provider import AIError

MAX_RESPONSE_BYTES=1_000_000
_METRICS=local()
INFERENCE_ACTIVE=Event()


def _trace(event, **fields):
    """Optional timing trace (BRIDGE_AI_TRACE=<file>): timestamps and token counts only — never
    prompt or document text."""
    target = os.getenv('BRIDGE_AI_TRACE')
    if not target:
        return
    import threading as _threading
    line = json.dumps({'t': round(time.time(), 2), 'event': event, 'thread': _threading.current_thread().name, **fields})
    try:
        with open(target, 'a', encoding='utf-8') as handle:
            handle.write(line + '\n')
    except OSError:
        pass


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


class ResidentEngine:
    def __init__(self,idle_seconds=900):
        self._lock=RLock();self._process=None;self._directory=None;self._identity=None
        self._port=None;self._key=None;self._ready=False;self._last_used=0
        self._idle_seconds=idle_seconds;self._watcher_started=False
        self._opener=build_opener(ProxyHandler({}),_NoRedirect())

    def _request(self,route,payload=None,timeout=2):
        # URL is constructed exclusively from an app-reserved loopback port; no configurable host.
        url=f'http://127.0.0.1:{self._port}{route}'
        data=None if payload is None else json.dumps(payload,ensure_ascii=False).encode('utf-8')
        request=Request(url,data=data,headers={'Authorization':'Bearer '+self._key,'Content-Type':'application/json'},
                        method='GET' if payload is None else 'POST')
        with self._opener.open(request,timeout=timeout) as response:
            raw=response.read(MAX_RESPONSE_BYTES+1)
        if len(raw)>MAX_RESPONSE_BYTES:raise ValueError('Engine response too large')
        return json.loads(raw)

    def _ensure(self,config):
        identity=(str(config.server_executable.resolve()),str(config.model.resolve()),config.threads,config.model.stat().st_mtime_ns,config.model.stat().st_size)
        if self._ready and self._identity==identity and self._process is not None and self._process.poll() is None:
            return True
        self._stop_locked()
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as reserved:
                reserved.bind(('127.0.0.1',0));self._port=reserved.getsockname()[1]
            self._directory=tempfile.TemporaryDirectory(prefix='workbaton-ai-')
            folder=Path(self._directory.name)
            self._key=secrets.token_urlsafe(32)
            key_file=folder/'api-key.txt';key_file.write_text(self._key,encoding='utf-8');key_file.chmod(0o600)
            settings=folder/'resident.json'
            settings.write_text(json.dumps({'executable':identity[0],'model':identity[1],
                                           'threads':config.threads,'port':self._port}),encoding='utf-8')
            settings.chmod(0o600)
            if getattr(sys,'frozen',False):
                args=[sys.executable,'--ai-worker',str(settings)]
            else:
                args=[sys.executable,str(Path(__file__).with_name('engine_worker.py')),str(settings)]
            self._process=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            self._identity=identity
            deadline=time.monotonic()+min(config.timeout,120)
            while time.monotonic()<deadline:
                if self._process.poll() is not None:raise OSError('Engine exited before ready')
                try:
                    health=self._request('/health',timeout=1)
                    if isinstance(health,dict) and health.get('status')=='ok':
                        self._ready=True;self._last_used=time.monotonic()
                        if not self._watcher_started:
                            self._watcher_started=True
                            Thread(target=self._idle_watch,daemon=True,name='workbaton-ai-idle').start()
                        return False
                except (HTTPError,URLError,OSError,ValueError,HTTPException):pass
                time.sleep(.1)
            raise TimeoutError('Engine startup timed out')
        except (OSError,ValueError,subprocess.SubprocessError):
            self._stop_locked()
            raise AIError('내장 AI를 준비하지 못했습니다. 메모리 여유·실행 엔진·로컬 실행 권한을 확인하세요.') from None

    def warmup(self,config):
        config.validate()
        _trace('warmup_wait')
        with self._lock:
            _trace('warmup_start')
            INFERENCE_ACTIVE.set()
            try:
                reused=self._ensure(config);self._last_used=time.monotonic()
                return reused
            finally:INFERENCE_ACTIVE.clear()

    def complete(self,prompt,config,max_tokens,grammar=None):
        config.validate();started=time.monotonic()
        with self._lock:
            INFERENCE_ACTIVE.set()
            try:
                reused=self._ensure(config);ready_at=time.monotonic()
                payload={'prompt':prompt,'n_predict':max_tokens,'temperature':.2,'seed':42,
                         'stream':False,'cache_prompt':True,'id_slot':0,
                         'stop':['<|im_end|>','<|endoftext|>']}
                if grammar:payload['grammar']=grammar
                _trace('complete_start',max_tokens=max_tokens,prompt_chars=len(prompt))
                try:
                    result=self._request('/completion',payload,timeout=config.timeout)
                    _trace('complete_end',prompt_n=(result.get('timings') or {}).get('prompt_n'),predicted_n=(result.get('timings') or {}).get('predicted_n'))
                    if not isinstance(result,dict) or not isinstance(result.get('content'),str):raise ValueError
                except (HTTPError,URLError,OSError,ValueError,HTTPException):
                    # A timed-out request must not keep generating in the background or reuse stale KV state.
                    self._stop_locked()
                    raise AIError('내장 AI 답변을 받지 못했습니다. 잠시 후 다시 시도하거나 질문 범위를 줄여 주세요.') from None
                self._last_used=time.monotonic()
                _METRICS.value={'reused_model':reused,'startup_seconds':round(ready_at-started,3),
                    'inference_seconds':round(self._last_used-ready_at,3),'total_seconds':round(self._last_used-started,3),
                    'tokens_cached':result.get('tokens_cached',0),'timings':result.get('timings',{})}
                if result.get('truncated') or result.get('stop_type')=='limit':
                    raise AIError('답변 길이 한도에 도달했습니다. 자세한 답변을 선택하거나 질문 범위를 줄여 주세요.')
                return result['content']
            finally:INFERENCE_ACTIVE.clear()

    def apply_template(self,config,messages):
        """Format chat messages with the model's own (GGUF-embedded) template."""
        config.validate()
        with self._lock:
            INFERENCE_ACTIVE.set()
            try:
                self._ensure(config)
                try:
                    result=self._request('/apply-template',{'messages':messages,
                        'chat_template_kwargs':{'enable_thinking':False}},timeout=30)
                    prompt=result.get('prompt') if isinstance(result,dict) else None
                    if not isinstance(prompt,str) or not prompt:raise ValueError
                except (HTTPError,URLError,OSError,ValueError,HTTPException):
                    raise AIError('이 모델의 대화 형식을 적용하지 못했습니다. BRIDGE_PROMPT_FORMAT 설정이나 모델 파일을 확인하세요.') from None
                self._last_used=time.monotonic()
                return prompt
            finally:INFERENCE_ACTIVE.clear()

    def stream(self,prompt,config,max_tokens,grammar=None):
        """Yield generated text pieces as the engine produces them (SSE).

        Same loopback/auth/cleanup rules as complete(). The engine lock is held until
        the generator finishes or is closed, so a consumer that stops early still
        releases it; an interrupted stream stops the engine so no stale generation or
        KV state survives."""
        config.validate();started=time.monotonic()
        with self._lock:
            INFERENCE_ACTIVE.set()
            finished=False
            try:
                reused=self._ensure(config);ready_at=time.monotonic()
                payload={'prompt':prompt,'n_predict':max_tokens,'temperature':.2,'seed':42,
                         'stream':True,'cache_prompt':True,'id_slot':0,
                         'stop':['<|im_end|>','<|endoftext|>']}
                if grammar:payload['grammar']=grammar
                request=Request(f'http://127.0.0.1:{self._port}/completion',
                                data=json.dumps(payload,ensure_ascii=False).encode('utf-8'),
                                headers={'Authorization':'Bearer '+self._key,'Content-Type':'application/json'},method='POST')
                final=None;received=0
                _trace('stream_start',max_tokens=max_tokens,prompt_chars=len(prompt))
                try:
                    with self._opener.open(request,timeout=config.timeout) as response:
                        for raw in response:
                            received+=len(raw)
                            if received>MAX_RESPONSE_BYTES:raise ValueError('Engine response too large')
                            line=raw.strip()
                            if not line.startswith(b'data:'):continue
                            event=json.loads(line[5:].strip())
                            if not isinstance(event,dict):raise ValueError
                            piece=event.get('content','')
                            if not isinstance(piece,str):raise ValueError
                            if piece:yield piece
                            if event.get('stop'):
                                final=event;break
                    if final is None:raise ValueError('Stream ended without a final event')
                except (HTTPError,URLError,OSError,ValueError,HTTPException):
                    self._stop_locked()
                    raise AIError('내장 AI 답변을 받지 못했습니다. 잠시 후 다시 시도하거나 질문 범위를 줄여 주세요.') from None
                self._last_used=time.monotonic()
                _METRICS.value={'reused_model':reused,'startup_seconds':round(ready_at-started,3),
                    'inference_seconds':round(self._last_used-ready_at,3),'total_seconds':round(self._last_used-started,3),
                    'tokens_cached':final.get('tokens_cached',0),'timings':final.get('timings',{})}
                finished=True
                if final.get('truncated') or final.get('stop_type')=='limit':
                    raise AIError('답변 길이 한도에 도달했습니다. 자세한 답변을 선택하거나 질문 범위를 줄여 주세요.')
            finally:
                _trace('stream_end',finished=finished)
                if not finished and self._process is not None:
                    # Consumer stopped early (closed generator): do not leave generation running.
                    self._stop_locked()
                INFERENCE_ACTIVE.clear()

    def _stop_locked(self):
        process=self._process;directory=self._directory
        self._process=None;self._directory=None;self._ready=False;self._identity=None
        if process is not None:
            try:
                if process.stdin:process.stdin.close()
                process.wait(timeout=10)
            except (OSError,subprocess.TimeoutExpired):
                try:process.kill();process.wait(timeout=3)
                except (OSError,subprocess.TimeoutExpired):pass
        if directory is not None:
            try:directory.cleanup()
            except OSError:pass
        self._port=None;self._key=None

    def stop(self):
        with self._lock:self._stop_locked()

    def status(self):
        with self._lock:
            return {'running':bool(self._ready and self._process is not None and self._process.poll() is None),
                    'model':self._identity[1] if self._identity else None}

    def expire_idle(self,now=None):
        with self._lock:
            if self._ready and (time.monotonic() if now is None else now)-self._last_used>self._idle_seconds:
                self._stop_locked();return True
            return False

    def _idle_watch(self):
        while True:
            time.sleep(10)
            self.expire_idle()


def inference_stats():
    return dict(getattr(_METRICS,'value',{}))


ENGINE=ResidentEngine()
atexit.register(ENGINE.stop)
