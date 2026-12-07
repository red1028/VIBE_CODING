"""One local background index worker; no listeners, external services, or Streamlit calls."""
from __future__ import annotations
from pathlib import Path
from threading import Event, Lock, Semaphore, Thread
import uuid
import time

from resident_ai import INFERENCE_ACTIVE

from file_index import database_path, validate_root, scan_folder, index_contents, list_roots, queue_pdf_ocr


class _Cancelled(Exception):
    pass


class IndexJobs:
    def __init__(self):
        self._lock=Lock();self._slot=Semaphore(1);self._jobs={}

    def start(self, raw, db=None, include_ocr=False):
        root=str(validate_root(raw));db=str(Path(db or database_path()).resolve())
        with self._lock:
            for job in self._jobs.values():
                if job['root']==root and job['db']==db and job['state'] in ('queued','scanning','indexing'):
                    return job['id']
            ident=uuid.uuid4().hex
            job={'id':ident,'root':root,'db':db,'state':'queued','done':0,'total':0,'errors':[],
                 'include_ocr':include_ocr,'metadata':None,'cancel':Event()}
            thread=Thread(target=self._run,args=(ident,),daemon=True,name='workbaton-content-index')
            job['thread']=thread;self._jobs[ident]=job
            completed=[k for k,v in self._jobs.items() if v['state'] in ('done','cancelled','error')]
            for old in completed[:-20]:self._jobs.pop(old,None)
        thread.start()
        return ident

    def _update(self,ident,**changes):
        with self._lock:self._jobs[ident].update(changes)

    def _run(self,ident):
        with self._slot:
            with self._lock:job=self._jobs[ident]
            try:
                if job['cancel'].is_set():raise _Cancelled
                self._update(ident,state='scanning')
                metadata=scan_folder(job['root'],job['db'])
                self._update(ident,metadata=metadata,errors=list(metadata['errors']))
                if job['cancel'].is_set():raise _Cancelled
                if job['include_ocr']:queue_pdf_ocr(job['root'],job['db'])
                stats=next(r for r in list_roots(job['db']) if r['path']==job['root'])
                self._update(ident,state='indexing',total=stats['pending'])
                while True:
                    if job['cancel'].is_set():raise _Cancelled
                    base=job['done']
                    def progress(done,total):
                        while INFERENCE_ACTIVE.is_set():
                            if job['cancel'].is_set():raise _Cancelled
                            time.sleep(.1)
                        self._update(ident,done=base+done)
                        if job['cancel'].is_set():raise _Cancelled
                    result=index_contents(job['root'],job['db'],batch_size=25,
                                          on_progress=progress,include_ocr=job['include_ocr'])
                    with self._lock:job['errors'].extend(result['errors'])
                    if not (result['indexed']+result['no_text']+len(result['errors'])):break
                self._update(ident,state='done')
            except _Cancelled:
                self._update(ident,state='cancelled')
            except Exception as exc:
                self._update(ident,state='error',error=str(exc)[:300])

    def snapshots(self,db=None):
        db=str(Path(db or database_path()).resolve())
        with self._lock:
            return [{k:v for k,v in job.items() if k not in ('cancel','thread')} for job in self._jobs.values() if job['db']==db]

    def cancel(self,ident):
        with self._lock:
            job=self._jobs.get(ident)
            if job:job['cancel'].set()

    def wait(self,ident,timeout=30):
        with self._lock:thread=self._jobs[ident]['thread']
        thread.join(timeout)
        if thread.is_alive():raise TimeoutError('Index worker did not finish')
        with self._lock:return self._jobs[ident]['state']


JOBS=IndexJobs()
