import os, shutil, subprocess, re

def recognize(path):
    exe = os.getenv('TESSERACT_CMD') or shutil.which('tesseract')
    if not exe:
        raise RuntimeError('Tesseract not installed')
    result = subprocess.run([exe, str(path), 'stdout', '-l', os.getenv('OCR_LANG','kor+eng'), '--psm','6'], capture_output=True, timeout=60, check=True)
    return [{'text': line.strip(), 'confidence': None} for line in result.stdout.decode('utf-8').splitlines() if line.strip()]

def extract(text):
    info = {}
    patterns = {'email':r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', 'mobile':r'01[016789][ -]?\d{3,4}[ -]?\d{4}', 'phone':r'0(?:2|[3-6][1-5])[ -]?\d{3,4}[ -]?\d{4}', 'website':r'(?:https?://|www\.)[^\s]+'}
    for k,p in patterns.items():
        m=re.search(p,text)
        if m: info[k]=m.group(0)
    labels={'name':'(?:이름|성명|Name)', 'company':'(?:회사|기관|Company)', 'department':'(?:부서|Department)', 'position':'(?:직급|직책|Title)', 'address':'(?:주소|Address)'}
    for k,p in labels.items():
        m=re.search(r'^'+p+r'\s*[:：]\s*(.+)$',text,re.M|re.I)
        if m: info[k]=m.group(1).strip()
    return info
