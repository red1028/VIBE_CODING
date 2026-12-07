import shutil, os
from pathlib import Path
import pytest
from app.local_ocr import recognize, extract

def test_extract():
    assert extract('Name: Alex Example\nCompany: Example Energy\nEmail: alex@example.invalid')['name']=='Alex Example'

def test_real_ocr(monkeypatch):
    if not shutil.which('tesseract'): pytest.skip('Tesseract absent')
    monkeypatch.setenv('OCR_LANG','eng')
    lines=recognize(Path(__file__).resolve().parents[1]/'samples/sample-card.png')
    info=extract('\n'.join(x['text'] for x in lines))
    assert info['email']=='alex@example.invalid'
    assert info['name']=='Alex Example'
