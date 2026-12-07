"""Synthetic documents only; all extraction and OCR runs locally without sockets."""
import io
import os
import struct
import sys
import tempfile
import unittest
import zlib
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import pymupdf as fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from engine import SUPPORTED, content_fingerprint, extract
from hwp_reader import decode_paragraph, decompress_section, read_hwp, section_paragraphs
from pdf_reader import read_pdf, tessdata_path
from local_folder import sync_local_upload
from assistant_core import load_knowledge
from source_manager import sync, preview


def record(text, extended=False):
    payload = text.encode('utf-16le')
    if extended or len(payload) >= 4095:
        return struct.pack('<II', 67 | (1 << 10) | (0xFFF << 20), len(payload)) + payload
    return struct.pack('<I', 67 | (1 << 10) | (len(payload) << 20)) + payload


def synthetic_hwp(text='11월 20일까지 업무 계획을 제출합니다.\r', compressed=True, flags=0):
    """Minimal synthetic CFB container, not a Hancom-authored compatibility sample."""
    end, free = 0xFFFFFFFE, 0xFFFFFFFF
    header = bytearray(512)
    header[:8] = bytes.fromhex('D0CF11E0A1B11AE1')
    struct.pack_into('<HHHHH', header, 24, 0x3E, 3, 0xFFFE, 9, 6)
    struct.pack_into('<IIIIIIIII', header, 40, 0, 1, 0, 0, 4096, end, 0, end, 0)
    struct.pack_into('<109I', header, 76, 17, *([free] * 108))

    def directory(name, kind, start=end, size=0, right=free, child=free):
        entry = bytearray(128)
        label = (name + '\0').encode('utf-16le')
        entry[:len(label)] = label
        struct.pack_into('<HBBIII', entry, 64, len(label), kind, 1, free, right, child)
        struct.pack_into('<IQ', entry, 116, start, size)
        return entry

    directories = (directory('Root Entry', 5, child=1)
                   + directory('FileHeader', 2, 1, 4096, right=2)
                   + directory('BodyText', 1, child=3)
                   + directory('Section0', 2, 9, 4096))
    fileheader = bytearray(4096)
    fileheader[:17] = b'HWP Document File'
    struct.pack_into('<II', fileheader, 32, 0x05000300, flags | int(compressed))
    body = record(text)
    if compressed:
        encoder = zlib.compressobj(wbits=-15)
        body = encoder.compress(body) + encoder.flush()
        body = body.ljust(4096, b'\0')
    else:
        remaining = 4096 - len(body)
        body += struct.pack('<I', (remaining - 4) << 20) + b'\0' * (remaining - 4)
    if len(body) != 4096:
        raise ValueError('Synthetic fixture too large')
    fat = [free] * 128
    fat[0] = end
    for first in (1, 9):
        for sector in range(first, first + 7):
            fat[sector] = sector + 1
        fat[first + 7] = end
    fat[17] = 0xFFFFFFFD
    return bytes(header + directories + fileheader + body + struct.pack('<128I', *fat))


def synthetic_pdf(scanned=False, hybrid=False, korean=False):
    source = fitz.open()
    page = source.new_page(width=600, height=220)
    message = '11월 20일까지 연간 업무 계획을 제출합니다.' if korean else 'Submit annual report by November 20.'
    fontname = 'korea' if korean else 'helv'
    windows_font = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts' / 'malgun.ttf'
    if korean and windows_font.is_file():
        page.insert_font(fontname='test_korean', fontfile=str(windows_font))
        fontname = 'test_korean'
    page.insert_text((30, 80), message, fontsize=22, fontname=fontname)
    if not scanned:
        data = source.tobytes()
        source.close()
        return data
    image = page.get_pixmap(dpi=200).tobytes('png')
    result = fitz.open()
    target = result.new_page(width=600, height=260 if hybrid else 220)
    if hybrid:
        target.insert_text((30, 25), 'Native text header', fontsize=12)
    target.insert_image(fitz.Rect(0, 40 if hybrid else 0, 600, 260 if hybrid else 220), stream=image)
    data = result.tobytes()
    result.close()
    source.close()
    return data


class HwpTests(unittest.TestCase):
    def test_real_ole_container_compressed_and_uncompressed(self):
        for compressed in (False, True):
            with self.subTest(compressed=compressed):
                data = synthetic_hwp(compressed=compressed)
                blocks = read_hwp(data)
                self.assertEqual(blocks, [('Section0 1번째 문단', '11월 20일까지 업무 계획을 제출합니다.')])
                evidence, logs = extract([('합성자료.hwp', data)])
                self.assertEqual(len(evidence), 1, logs)
                self.assertIn('11월', evidence[0].text)

    def test_controls_and_surrogate_pairs(self):
        payload = ('담당자'.encode('utf-16le') + struct.pack('<H', 9) + b'\0' * 14
                   + '홍길동 😀'.encode('utf-16le') + struct.pack('<H', 11)
                   + b'tbl payload!' + struct.pack('<H', 11) + ' 확인\r'.encode('utf-16le'))
        self.assertEqual(decode_paragraph(payload), '담당자\t홍길동 😀 확인')

    def test_extended_record_and_nested_table_paragraphs(self):
        text = '연간 계획 ' * 1000
        self.assertEqual(list(section_paragraphs(record(text, extended=True))), [text.strip()])
        nested = record('본문\r') + struct.pack('<I', 77 | (2 << 10)) + record('표 셀 업무\r')
        self.assertEqual(list(section_paragraphs(nested)), ['본문', '표 셀 업무'])

    def test_protected_invalid_and_old_files_are_rejected(self):
        for flag in (2, 4, 16, 256, 1024):
            with self.subTest(flag=flag), self.assertRaisesRegex(ValueError, '암호·배포용·DRM'):
                read_hwp(synthetic_hwp(flags=flag))
        with self.assertRaisesRegex(ValueError, 'HWP 5.x'):
            read_hwp(b'HWP Document File V3.00')
        evidence, logs = extract([('invalid.hwp', b'invalid')])
        self.assertEqual(evidence, [])
        self.assertTrue(logs[0].startswith('오류:'))

    def test_truncated_records_and_decompression_limit(self):
        for data in (b'x', struct.pack('<I', 67 | (20 << 20)),
                     struct.pack('<I', 67 | (0xFFF << 20))):
            with self.assertRaises(ValueError):
                list(section_paragraphs(data))
        with self.assertRaises(ValueError):
            decode_paragraph(b'X')
        with self.assertRaises(ValueError):
            decode_paragraph(struct.pack('<H', 11))
        encoder = zlib.compressobj(wbits=-15)
        compressed = encoder.compress(b'X' * 1000) + encoder.flush()
        with patch('hwp_reader.MAX_SECTION_BYTES', 100), self.assertRaises(ValueError):
            decompress_section(compressed)
        with self.assertRaises(ValueError):
            decompress_section(compressed[:-2])

    def test_failed_reupload_preserves_previous_knowledge(self):
        with tempfile.TemporaryDirectory() as temporary:
            db = Path(temporary) / 'knowledge.sqlite3'
            valid = synthetic_hwp()
            first = sync_local_upload([('업무.hwp', valid)], '합성', db)
            self.assertEqual(first['changed'], 1)
            second = sync_local_upload([('업무.hwp', valid)], '합성', db)
            self.assertEqual(second['unchanged'], 1)
            failed = sync_local_upload([('업무.hwp', b'invalid')], '합성', db)
            self.assertTrue(failed['errors'])
            self.assertEqual(len(load_knowledge(db)), 1)


class PdfTests(unittest.TestCase):
    def test_text_pdf_does_not_require_ocr(self):
        with patch('pdf_reader.tessdata_path', side_effect=AssertionError('Unexpected OCR')):
            blocks = read_pdf(synthetic_pdf())
        self.assertEqual(blocks[0][0], '1쪽')
        self.assertIn('November 20', blocks[0][1])

    def test_actual_english_scan_and_hybrid(self):
        for hybrid in (False, True):
            with self.subTest(hybrid=hybrid):
                blocks = read_pdf(synthetic_pdf(scanned=True, hybrid=hybrid))
                self.assertIn('OCR', blocks[0][0])
                self.assertIn('November', blocks[0][1])
                if hybrid:
                    self.assertIn('Native text header', blocks[0][1])

    def test_actual_korean_scan(self):
        blocks = read_pdf(synthetic_pdf(scanned=True, korean=True))
        text = ''.join(blocks[0][1].split())
        self.assertIn('11월20일', text)
        self.assertIn('계획', text)

    def test_korean_scan_whole_sentence_and_date_accuracy(self):
        """Not just one word: the whole sentence and the date must survive OCR."""
        import re as _re
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
        from eval_ocr import cer
        from date_candidates import parse_date_candidates
        truth = '11월 20일까지 연간 업무 계획을 제출합니다.'
        text = read_pdf(synthetic_pdf(scanned=True, korean=True))[0][1]
        self.assertLess(cer(truth, text), 0.05, text)
        self.assertIn('2026-11-20', [c['due_date'] for c in parse_date_candidates(text, reference_date=__import__('datetime').date(2026, 11, 8))])
        self.assertFalse(_re.search(r'[A-Za-z]{3,}', text), text)          # no Latin garbage in a Korean line

    def test_english_scan_is_not_harmed_by_korean_first(self):
        text = read_pdf(synthetic_pdf(scanned=True))[0][1]
        self.assertIn('Submit annual report', ' '.join(text.split()))

    def test_invented_korean_syllables_do_not_beat_a_clean_reading(self):
        """Windows/Malgun regression: the Korean model added '위', ']', '호' and won on Hangul count."""
        from pdf_reader import ocr_quality
        clean = '11월20일까지연간업무계획을제출합 니다.'
        for invented in ('11 위월20 2]일까지연간업무계획을제출합니다.호',          # bracket + glued after end
                         '미결사항: 교재인쇄수량미정, 상소협의중.혀이주',           # glued after end
                         '혼\n매월10 일까지예산집행실적을보고합 을보고합니니다.',   # stray line + repeated chunk
                         '교육결과그으겨 보고는12.ㄴ 5.까지종무과에제출합니다.'):   # lone jamo
            with self.subTest(invented=invented):
                self.assertLess(ocr_quality(invented), ocr_quality(self._stripped(invented)), invented)
        self.assertGreater(ocr_quality(clean), ocr_quality('11 위월20 2]일까지연간업무계획을제출합니다.호'))

    @staticmethod
    def _stripped(text):
        """The same reading without the invented parts."""
        return {'11 위월20 2]일까지연간업무계획을제출합니다.호': '11월20일까지연간업무계획을제출합니다.',
                '미결사항: 교재인쇄수량미정, 상소협의중.혀이주': '미결사항: 교재인쇄수량미정, 상소협의중.',
                '혼\n매월10 일까지예산집행실적을보고합 을보고합니니다.': '매월10 일까지예산집행실적을보고합니다.',
                '교육결과그으겨 보고는12.ㄴ 5.까지종무과에제출합니다.': '교육결과 보고는12. 5.까지종무과에제출합니다.'}[text]

    def test_official_document_headings_are_not_noise(self):
        from pdf_reader import ocr_noise
        for heading in ('1. 개요', '가. 추진 배경', '붙임 1. 교육 운영 계획(안) 1부.', '끝.', '제출합니다.'):
            self.assertEqual(ocr_noise(heading), 0, heading)

    def test_korean_first_rereads_when_mixed_reading_is_empty(self):
        """An empty kor+eng reading is not an 'English page': read again with the Korean model."""
        import pdf_reader
        readings = {'kor+eng': '  \n', 'kor': '협조 부서: 기획예산과'}
        with patch('pdf_reader._ocr', side_effect=lambda page, language, dpi, full=True: readings[language]):
            self.assertEqual(pdf_reader.ocr_page_text(fitz.open().new_page(), strategy='korfirst'), '협조 부서: 기획예산과')
        readings['kor'] = ''
        with patch('pdf_reader._ocr', side_effect=lambda page, language, dpi, full=True: readings[language]):
            self.assertEqual(pdf_reader.ocr_page_text(fitz.open().new_page(), strategy='korfirst').strip(), '')

    def test_ocr_spacing_artifacts_are_normalized_without_touching_tables(self):
        from pdf_reader import normalize_ocr_text
        self.assertEqual(normalize_ocr_text('매월     1 0 일까지'), '매월 10 일까지')
        self.assertEqual(normalize_ocr_text('보고는12.   5. 까지'), '보고는12. 5. 까지')
        self.assertEqual(normalize_ocr_text('보고는12. 5 . 까지'), '보고는12. 5. 까지')
        self.assertEqual(normalize_ocr_text('표 1 2 3 합계'), '표 1 2 3 합계')

    def test_missing_models_gives_actionable_error(self):
        with tempfile.TemporaryDirectory() as temporary, patch.dict(os.environ, {'BRIDGE_TESSDATA': temporary}):
            with self.assertRaisesRegex(ValueError, 'OCR 모델'):
                read_pdf(synthetic_pdf(scanned=True))

    def test_limits_and_empty_documents_are_explicit(self):
        with patch('pdf_reader.MAX_PDF_PAGES', 0), self.assertRaisesRegex(ValueError, '나누어'):
            read_pdf(synthetic_pdf())
        with patch('pdf_reader.MAX_OCR_PAGES', 0), self.assertRaisesRegex(ValueError, '나누어'):
            read_pdf(synthetic_pdf(scanned=True))
        empty = fitz.open()
        empty.new_page()
        data = empty.tobytes()
        empty.close()
        with self.assertRaisesRegex(ValueError, '글자'):
            read_pdf(data)

    def test_pdf_with_password_is_rejected(self):
        document = fitz.open(stream=synthetic_pdf(), filetype='pdf')
        encrypted = document.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256,
                                     owner_pw='owner', user_pw='user')
        document.close()
        with self.assertRaisesRegex(ValueError, '암호'):
            read_pdf(encrypted)

    def test_new_reader_fingerprint_is_versioned(self):
        import hashlib
        self.assertIn('.hwp', SUPPORTED)
        self.assertNotEqual(content_fingerprint('scan.pdf', b'same'), hashlib.sha256(b'same').hexdigest())
        self.assertEqual(content_fingerprint('note.txt', b'same'), hashlib.sha256(b'same').hexdigest())
        self.assertTrue(Path(tessdata_path()).is_dir())

    def test_folder_sync_supports_formats_and_upgrades_old_pdf_index(self):
        import hashlib
        import sqlite3
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / 'documents'
            root.mkdir()
            db = Path(temporary) / 'state.sqlite3'
            pdf = synthetic_pdf(scanned=True)
            (root / 'scan.pdf').write_bytes(pdf)
            (root / 'plan.hwp').write_bytes(synthetic_hwp())
            with patch.dict(os.environ, {'BRIDGE_ALLOWED_ROOTS': temporary}):
                self.assertEqual(len(preview(root, db)['files']), 2)
                self.assertEqual(sync(root, db)['changed'], 2)
                self.assertEqual(sync(root, db)['unchanged'], 2)
                with closing(sqlite3.connect(db)) as connection, connection:
                    connection.execute('UPDATE source_files SET sha256=? WHERE relative_path=?',
                                       (hashlib.sha256(pdf).hexdigest(), 'scan.pdf'))
                upgraded = sync(root, db)
                self.assertEqual(upgraded['changed'], 1)
                self.assertEqual(upgraded['unchanged'], 1)
                self.assertEqual(len(load_knowledge(db)), 2)

    def test_ocr_failure_does_not_erase_previous_uploaded_knowledge(self):
        with tempfile.TemporaryDirectory() as temporary:
            db = Path(temporary) / 'state.sqlite3'
            data = synthetic_pdf(scanned=True)
            first = sync_local_upload([('scan.pdf', data)], '합성', db)
            self.assertEqual(first['changed'], 1)
            before = load_knowledge(db)
            with patch.dict(os.environ, {'BRIDGE_TESSDATA': temporary}):
                failed = sync_local_upload([('scan.pdf', data + b'\n')], '합성', db)
            self.assertTrue(failed['errors'])
            self.assertEqual(load_knowledge(db), before)


if __name__ == '__main__':
    unittest.main()


class MailTests(unittest.TestCase):
    """E-mail (.eml): headers, body, supported attachments, broken attachment isolation."""

    def mail(self, attachments=(), html=False):
        from email.message import EmailMessage
        m = EmailMessage()
        m['From'], m['To'], m['Subject'] = '가상팀 <a@example.invalid>', '운영과', '[협조] 회신 요청'
        m.set_content('회신은 11. 16. 18:00까지 부탁드립니다.\n\n강사료 기준은 협의 중입니다.')
        if html:
            m.add_alternative('<p>HTML 본문 <b>강조</b></p>', subtype='html')
        for name, data, sub in attachments:
            m.add_attachment(data, maintype='application', subtype=sub, filename=name)
        return bytes(m)

    def test_headers_body_and_attachment_are_evidence(self):
        from engine import extract
        from demo import sample_documents
        docx = dict(sample_documents())['체험용_교육운영계획.docx']
        ev, log = extract([('협조.eml', self.mail([('계획.docx', docx, 'octet-stream')], html=True))])
        self.assertTrue(log[0].startswith('처리'), log)
        locations = [e.location for e in ev]
        self.assertEqual(locations[0], '메일 머리글')
        self.assertIn('제목: [협조] 회신 요청', ev[0].text)
        self.assertTrue(any('11. 16. 18:00' in e.text for e in ev))
        self.assertTrue(any(l.startswith('첨부 계획.docx') for l in locations))
        self.assertFalse(any('HTML 본문' in e.text for e in ev))   # plain text preferred

    def test_broken_or_unsupported_attachments_are_warnings_not_evidence(self):
        from engine import extract
        ev, log = extract([('협조.eml', self.mail([('깨짐.xlsx', b'not a zip', 'octet-stream'), ('그림.png', b'x', 'octet-stream')]))])
        self.assertTrue(log[-1].startswith('처리'), log)
        self.assertTrue(any(l.startswith('경고:') and '깨짐.xlsx' in l for l in log), log)
        self.assertFalse(any('읽지 못했' in e.text or '깨짐.xlsx' in e.location for e in ev))   # never evidence
        self.assertTrue(any('11. 16. 18:00' in e.text for e in ev))                              # the mail itself kept

    def test_forwarded_mails_are_read_with_their_source_path(self):
        from email.message import EmailMessage
        from engine import extract
        original = EmailMessage(); original['Subject'] = '원 메일'; original.set_content('원 메일 본문: 회신은 11. 20.까지 부탁드립니다.')
        first = EmailMessage(); first['Subject'] = '1차 전달'; first.set_content('1차 전달 본문'); first.add_attachment(original)
        outer = EmailMessage(); outer['Subject'] = '전달'; outer.set_content('아래 메일을 전달합니다.'); outer.add_attachment(first)
        ev, log = extract([('전달.eml', bytes(outer))])
        body = next(e for e in ev if '원 메일 본문' in e.text)
        self.assertEqual(body.location, '첨부 메일 1차 전달.eml · 첨부 메일 원 메일.eml · 메일 본문 1문단')
        third = EmailMessage(); third['Subject'] = '3차'; third.set_content('겉 메일'); third.add_attachment(outer)
        ev, log = extract([('깊은전달.eml', bytes(third))])
        self.assertTrue(any('단계보다 깊게' in l for l in log), log)


class ProtectedFileTests(unittest.TestCase):
    """Password/DRM-protected files get a plain-language reason instead of a parser error."""

    def test_protection_reasons(self):
        from engine import extract, protection_reason
        ole = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + b'\x00' * 600
        self.assertIn('암호가 걸린 오피스 문서', protection_reason('보고.docx', ole))
        self.assertIn('문서보안(DRM)', protection_reason('계획.hwpx', b'<## DRM wrapper ##>' + b'\x00' * 100))
        self.assertIn('문서보안(DRM)', protection_reason('공문.pdf', b'ENCRYPTED' * 10))
        self.assertIn('문서보안(DRM)', protection_reason('공문.hwp', b'PK\x03\x04'))
        self.assertIsNone(protection_reason('정상.pdf', b'\n%PDF-1.7 ...'))
        self.assertIsNone(protection_reason('메모.txt', b'anything'))
        _, log = extract([('보고.docx', ole), ('깨짐.xlsx', b'PK\x03\x04broken')])
        self.assertIn('보호된 문서', log[0])
        self.assertIn('손상', log[1])
        self.assertNotIn('File is not a zip file', ' '.join(log))
