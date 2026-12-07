"""Keep the native local engine alive only while its owning app's stdin pipe is open."""
from __future__ import annotations
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Event, Thread


def worker_main(settings_file):
    settings_file=Path(settings_file)
    config=json.loads(settings_file.read_text(encoding='utf-8'))
    executable=Path(config['executable']).resolve()
    model=Path(config['model']).resolve()
    key_file=settings_file.with_name('api-key.txt')
    if not 1<=int(config['port'])<=65535 or not 1<=int(config['threads'])<=32:
        raise ValueError('Invalid engine configuration')
    args=[str(executable),'-m',str(model),'--host','127.0.0.1','--port',str(config['port']),
          '--api-key-file',str(key_file),'--no-webui','--no-slots','--log-disable',
          '-np','1','-c','4096','-t',str(config['threads']),'-tb',str(config['threads']),
          '-ngl','0','--no-warmup','--no-context-shift','--offline']
    env={k:v for k,v in os.environ.items() if not k.startswith(('LLAMA_ARG_','LLAMA_LOG_'))
         and k not in ('LLAMA_API_KEY','HF_TOKEN')}
    env.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    stop=Event();process=None
    def monitor_owner():
        try:sys.stdin.buffer.read()
        finally:stop.set()
    try:
        process=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
            env=env,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        Thread(target=monitor_owner,daemon=True,name='workbaton-ai-lifeline').start()
        while process.poll() is None and not stop.wait(.2):pass
        return process.returncode or 0
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            try:process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill();process.wait(timeout=3)
        # Only the two credentials/config files we own; never recursively remove arbitrary data.
        if settings_file.name=='resident.json' and settings_file.parent.name.startswith('workbaton-ai-'):
            settings_file.unlink(missing_ok=True);key_file.unlink(missing_ok=True)
            try:settings_file.parent.rmdir()
            except OSError:pass


if __name__=='__main__':
    raise SystemExit(worker_main(sys.argv[1]))
