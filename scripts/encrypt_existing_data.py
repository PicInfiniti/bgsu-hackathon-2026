"""One-time migration: encrypt player data that is still stored as plain text.

Needs DATA_ENCRYPTION_KEY in backend/.env (or the environment). A backup copy of the database
is written first. Already-encrypted values are skipped, so running it twice is safe.

    python scripts/encrypt_existing_data.py [--db backend/coach.sqlite3] [--generate-key]
"""
import argparse
import shutil
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.config import load_environment  # noqa: E402
from backend.security import PREFIX, encryption_enabled, seal  # noqa: E402

# table -> (key column, columns that hold player data)
COLUMNS = {
    'meetings': ('id', ['body']),
    'extraction_runs': ('id', ['body']),
    'record_edits': ('id', ['field_changes']),
    'strategy_boards': ('id', ['body']),
    'notes': ('id', ['title', 'body', 'summary_json', 'segments_json']),
    'note_versions': ('id', ['body']),
    'players': ('id', ['first_name', 'last_name', 'nickname', 'photo']),
    'film_notes': ('id', ['text']),
}


def migrate(db_path):
    counts = {}
    with closing(sqlite3.connect(db_path)) as db, db:
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        for table, (key, cols) in COLUMNS.items():
            if table not in tables:
                continue
            present = {r[1] for r in db.execute(f'PRAGMA table_info({table})')}
            for col in [c for c in cols if c in present]:
                rows = db.execute(f'SELECT {key}, {col} FROM {table} WHERE {col} IS NOT NULL').fetchall()
                plain = [(seal(value), rid) for rid, value in rows if isinstance(value, str) and not value.startswith(PREFIX)]
                db.executemany(f'UPDATE {table} SET {col} = ? WHERE {key} = ?', plain)
                counts[f'{table}.{col}'] = len(plain)
    return counts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', default=str(ROOT / 'backend' / 'coach.sqlite3'))
    parser.add_argument('--generate-key', action='store_true', help='print a new key to put in backend/.env, then stop')
    args = parser.parse_args()
    if args.generate_key:
        from cryptography.fernet import Fernet
        print(Fernet.generate_key().decode())
        return
    load_environment()
    if not encryption_enabled():
        sys.exit('DATA_ENCRYPTION_KEY is not set. Run with --generate-key, add it to backend/.env, back it up, then run again.')
    db = Path(args.db)
    if not db.exists():
        sys.exit(f'No database at {db}.')
    backup = db.with_name(f'{db.name}-backup-before-encryption-{datetime.now():%Y%m%d-%H%M%S}')
    shutil.copy2(db, backup)
    print(f'Backup: {backup}')
    for field, n in migrate(db).items():
        print(f'{field}: {n} value(s) encrypted')
    print('Done. Keep DATA_ENCRYPTION_KEY safe: without it this data cannot be read.')


if __name__ == '__main__':
    main()
