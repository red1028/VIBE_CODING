"""Back up and reset only the two local databases. Stop the app/workers first."""
from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path
import sqlite3
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from assistant_core import connect
from source_manager import tables
from file_index import connect_index

DATABASES = ('bridge.sqlite3', 'file_index.sqlite3')
BUSINESS_TABLES = {
    'bridge.sqlite3': ('handover', 'knowledge', 'tasks', 'inbox', 'reports',
                       'approvals', 'guide_notes', 'source_files', 'source_evidence'),
    'file_index.sqlite3': ('pc_roots', 'pc_files', 'pc_file_fts'),
}


def reset_data(data_dir):
    directory = Path(data_dir).expanduser().resolve()
    directory.mkdir(parents=True, exist_ok=True)
    for name in DATABASES:
        for suffix in ('', '-wal', '-shm'):
            path = directory / (name + suffix)
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError(f'일반 DB 파일만 초기화할 수 있습니다: {path.name}')
    backup = directory / 'backups' / datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    backup.mkdir(parents=True)
    # Finish both SQLite-consistent backups before replacing either database.
    for name in DATABASES:
        path = directory / name
        if path.exists():
            source = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
            destination = sqlite3.connect(backup / name)
            try:
                source.backup(destination)
            finally:
                destination.close()
                source.close()
    counts = {}
    with tempfile.TemporaryDirectory(prefix='reset-', dir=directory) as staging:
        for name in DATABASES:
            path = Path(staging) / name
            con = connect(path) if name == 'bridge.sqlite3' else connect_index(path)
            try:
                if name == 'bridge.sqlite3':
                    tables(con)
                counts[name] = {table: con.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
                                for table in BUSINESS_TABLES[name]}
                if any(counts[name].values()):
                    raise RuntimeError('새 DB가 비어 있지 않습니다.')
                con.commit()
                con.execute('PRAGMA wal_checkpoint(TRUNCATE)')
            finally:
                con.close()
        for name in DATABASES:
            for suffix in ('-wal', '-shm'):
                (directory / (name + suffix)).unlink(missing_ok=True)
            (Path(staging) / name).replace(directory / name)
    return backup, counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', required=True, type=Path,
                        help='DB가 있는 폴더. 원본 문서 폴더를 지정하지 마세요.')
    parser.add_argument('--yes', action='store_true', help='앱·워커 종료 후 초기화에 동의')
    args = parser.parse_args()
    if not args.yes:
        parser.error('앱·워커를 종료한 뒤 --yes를 지정하세요. 기존 DB는 먼저 백업됩니다.')
    backup, counts = reset_data(args.data_dir)
    print('Backup:', backup)
    print('Empty business tables:', counts)


if __name__ == '__main__':
    main()
