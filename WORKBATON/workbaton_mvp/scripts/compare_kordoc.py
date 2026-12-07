"""Read-only local parser comparison. Outputs counts/hashes, never document text."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import zipfile
from defusedxml import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'app'))
from engine import _read_text
from kordoc_reader import VERSION,read_kordoc


@contextmanager
def basic_reader():
    old=os.environ.get('BRIDGE_HANGUL_READER');os.environ['BRIDGE_HANGUL_READER']='builtin'
    try:yield
    finally:
        if old is None:os.environ.pop('BRIDGE_HANGUL_READER',None)
        else:os.environ['BRIDGE_HANGUL_READER']=old


def compare(paths,output):
    results=[]
    for number,path in enumerate(paths,1):
        data=path.read_bytes();runs=[]
        if path.suffix.lower()=='.hwpx':
            with zipfile.ZipFile(path) as z:
                for name in z.namelist():
                    if name.startswith('Contents/section') and name.endswith('.xml'):
                        runs += [''.join((node.text or '').split()) for node in ET.fromstring(z.read(name)).iter()
                                 if node.tag.split('}')[-1]=='t' and len(''.join((node.text or '').split()))>=4]
        sample={'sample':number,'suffix':path.suffix.lower(),'sha256':hashlib.sha256(data).hexdigest(),'source_text_runs':len(runs)}
        for method in ('builtin','kordoc'):
            started=time.perf_counter()
            try:
                if method=='builtin':
                    with basic_reader():blocks=_read_text(path.name,data)
                else:blocks=read_kordoc(data,path.suffix.lower())
                combined=''.join(''.join(text.split()) for _,text in blocks)
                sample[method]={'ok':True,'seconds':round(time.perf_counter()-started,3),'blocks':len(blocks),
                    'source_runs_found':sum(run in combined for run in runs),'table_row_blocks':sum(' · 표 ' in loc for loc,_ in blocks),
                    'duplicate_exact_blocks':len(blocks)-len(set(text for _,text in blocks))}
            except Exception as exc:
                sample[method]={'ok':False,'error_type':type(exc).__name__}
        results.append(sample)
    result={'kordoc':VERSION,'ocr':False,'local_only':True,'samples':results,
            'limits':'Small local sample comparison. Text-run presence is not table accuracy, reading-order accuracy, or a representative benchmark.'}
    output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,indent=2,ensure_ascii=False))
    print(json.dumps(result,indent=2,ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('paths',nargs='+',type=Path)
    parser.add_argument('--output',type=Path,default=ROOT/'.runtime/kordoc-comparison.json')
    args=parser.parse_args();compare(args.paths,args.output)
