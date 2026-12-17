"""Write transcripts/search/d1.sql from search.sqlite, for: wrangler d1 execute badr-search --remote --file=...

It drops and recreates the tables, so each run replaces the whole index.
The FTS index is filled row by row: a single 'rebuild' over everything may exceed D1's per-query limits.
"""
import os, sqlite3

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
SRC = os.path.join(ROOT, 'transcripts', 'search', 'search.sqlite')
OUT = os.path.join(ROOT, 'transcripts', 'search', 'd1.sql')


def lit(v):
    if v is None:
        return 'NULL'
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def main():
    db = sqlite3.connect(SRC)
    with open(OUT, 'w') as f:
        f.write('''DROP TABLE IF EXISTS chunks_fts;
DROP TABLE IF EXISTS chunks;
DROP TABLE IF EXISTS lessons;
CREATE TABLE lessons (id TEXT PRIMARY KEY, channel TEXT, title TEXT, duration INTEGER);
CREATE TABLE chunks (id INTEGER PRIMARY KEY, channel TEXT, lessons TEXT, source TEXT, pdf_post TEXT, pdf_index INTEGER, page INTEGER, text TEXT, norm TEXT);
CREATE INDEX chunks_channel ON chunks(channel);
CREATE VIRTUAL TABLE chunks_fts USING fts5(norm, content='chunks', content_rowid='id', tokenize='trigram');
''')
        for r in db.execute('SELECT id, channel, title, duration FROM lessons'):
            f.write(f"INSERT INTO lessons VALUES ({','.join(map(lit, r))});\n")
        cols = 'id, channel, lessons, source, pdf_post, pdf_index, page, text, norm'
        for r in db.execute(f'SELECT {cols} FROM chunks ORDER BY id'):
            f.write(f"INSERT INTO chunks ({cols}) VALUES ({','.join(map(lit, r))});\n")
            f.write(f"INSERT INTO chunks_fts (rowid, norm) VALUES ({r[0]},{lit(r[8])});\n")
    print(OUT, os.path.getsize(OUT) // 1_000_000, 'MB')


if __name__ == '__main__':
    main()
