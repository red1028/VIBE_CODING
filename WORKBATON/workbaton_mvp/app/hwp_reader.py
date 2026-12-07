"""Read-only HWP 5.x paragraph extraction, including paragraphs in table cells.

본 제품은 한글과컴퓨터의 한글 문서 파일(.hwp) 공개 문서를 참고하여 개발하였습니다.
Specification: https://cdn.hancom.com/link/docs/한글문서파일형식_5.0_revision1.2.pdf
No macros, embedded executables, COM automation, or preview-only text are used.
"""
from __future__ import annotations

import io
import re
import struct
import zlib

MAX_SECTION_BYTES = 32_000_000
MAX_BODY_BYTES = 100_000_000
MAX_SECTIONS = 256
PARA_TEXT = 67
WIDE_CONTROLS = frozenset(range(1, 10)) | {11, 12} | frozenset(range(14, 24))


def decode_paragraph(payload):
    if len(payload) % 2:
        raise ValueError('HWP 문단의 UTF-16 길이가 올바르지 않습니다.')
    pieces = []
    position = 0
    plain_start = 0
    while position < len(payload):
        code = struct.unpack_from('<H', payload, position)[0]
        if code >= 32:
            position += 2
            continue
        pieces.append(payload[plain_start:position].decode('utf-16le'))
        width = 16 if code in WIDE_CONTROLS else 2
        if position + width > len(payload):
            raise ValueError('HWP 제어문자 데이터가 잘렸습니다.')
        if code == 9:
            pieces.append('\t')
        elif code in (10, 13):
            pieces.append('\n')
        elif code == 24:
            pieces.append('-')
        elif code in (30, 31):
            pieces.append(' ')
        position += width
        plain_start = position
    pieces.append(payload[plain_start:].decode('utf-16le'))
    return ''.join(pieces).strip()


def section_paragraphs(data):
    offset = 0
    records = 0
    while offset < len(data):
        if len(data) - offset < 4:
            raise ValueError('HWP 레코드 헤더가 잘렸습니다.')
        header = struct.unpack_from('<I', data, offset)[0]
        offset += 4
        size = header >> 20
        if size == 0xFFF:
            if len(data) - offset < 4:
                raise ValueError('HWP 확장 레코드 헤더가 잘렸습니다.')
            size = struct.unpack_from('<I', data, offset)[0]
            offset += 4
        if size > len(data) - offset:
            raise ValueError('HWP 레코드 본문이 잘렸습니다.')
        records += 1
        if records > 500_000:
            raise ValueError('HWP 레코드 개수 제한을 초과했습니다.')
        if header & 0x3FF == PARA_TEXT:
            text = decode_paragraph(data[offset:offset + size])
            if text:
                yield text
        offset += size


def decompress_section(data):
    decoder = zlib.decompressobj(-15)
    result = decoder.decompress(data, MAX_SECTION_BYTES + 1)
    if len(result) > MAX_SECTION_BYTES or decoder.unconsumed_tail:
        raise ValueError('HWP 압축 해제 크기 제한을 초과했습니다.')
    if not decoder.eof:
        raise ValueError('HWP 압축 데이터가 잘렸습니다.')
    return result


def read_hwp(data):
    import olefile

    if not olefile.isOleFile(io.BytesIO(data)):
        raise ValueError('HWP 5.x 형식이 아닙니다. 구형 HWP 3.x는 HWPX 또는 PDF로 변환해 등록하세요.')
    blocks = []
    total = 0
    with olefile.OleFileIO(io.BytesIO(data)) as container:
        if not container.exists('FileHeader'):
            raise ValueError('HWP FileHeader가 없습니다.')
        header = container.openstream('FileHeader').read(256)
        if len(header) < 256 or header[:32].rstrip(b'\0') != b'HWP Document File' or header[35] != 5:
            raise ValueError('지원되는 HWP 5.x 파일 헤더가 아닙니다.')
        flags = struct.unpack_from('<I', header, 36)[0]
        if flags & ((1 << 1) | (1 << 2) | (1 << 4) | (1 << 8) | (1 << 10)):
            raise ValueError('암호·배포용·DRM HWP는 지원하지 않습니다. 읽기 가능한 HWPX 또는 PDF 사본을 등록하세요.')
        sections = [entry for entry in container.listdir()
                    if len(entry) == 2 and entry[0] == 'BodyText' and re.fullmatch(r'Section\d+', entry[1])]
        sections.sort(key=lambda entry: int(entry[1][7:]))
        if not sections or len(sections) > MAX_SECTIONS:
            raise ValueError('HWP 본문 구역이 없거나 구역 수 제한을 초과했습니다.')
        for entry in sections:
            if container.get_size(entry) > MAX_SECTION_BYTES:
                raise ValueError('HWP 구역 크기 제한을 초과했습니다.')
            raw = container.openstream(entry).read()
            if flags & 1:
                raw = decompress_section(raw)
            total += len(raw)
            if total > MAX_BODY_BYTES:
                raise ValueError('HWP 전체 본문 크기 제한을 초과했습니다.')
            for number, text in enumerate(section_paragraphs(raw), 1):
                blocks.append((f'{entry[1]} {number}번째 문단', text))
    if not blocks:
        raise ValueError('HWP 본문에서 텍스트를 찾지 못했습니다. 이미지 문서는 PDF로 변환해 OCR을 사용하세요.')
    return blocks
