import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
DB_PATH = os.path.join(DATA_DIR, "app.db")
SCHEMA_PATH = os.path.join(BASE_DIR, "schema.sql")


def get_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.create_function("ulower", 1, lambda s: (s or "").lower())
    return conn


def init_db():
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        schema = f.read()
    conn = get_db()
    conn.executescript(schema)
    cols = [r["name"] for r in conn.execute("PRAGMA table_info(ideas)")]
    if "automation" not in cols:
        conn.execute("ALTER TABLE ideas ADD COLUMN automation TEXT DEFAULT 'manual'")
    scols = [r["name"] for r in conn.execute("PRAGMA table_info(steps)")]
    if "done" not in scols:
        conn.execute("ALTER TABLE steps ADD COLUMN done INTEGER DEFAULT 0")
    src_cols = [r["name"] for r in conn.execute("PRAGMA table_info(sources)")]
    if "kind" not in src_cols:
        conn.execute("ALTER TABLE sources ADD COLUMN kind TEXT DEFAULT ''")
    if "active" not in src_cols:
        conn.execute("ALTER TABLE sources ADD COLUMN active INTEGER DEFAULT 0")
    for col, dflt in [("last_test", "NULL"), ("last_test_n", "NULL"), ("last_test_err", "''")]:
        if col not in src_cols:
            conn.execute("ALTER TABLE sources ADD COLUMN %s %s" % (col, dflt))
    ocols = [r["name"] for r in conn.execute("PRAGMA table_info(orders)")]
    if "rejected" not in ocols:
        conn.execute("ALTER TABLE orders ADD COLUMN rejected INTEGER DEFAULT 0")
    for col, dflt in [("status", "'new'"), ("cat", "''"), ("invest", "''"), ("auto", "''"), ("note", "''")]:
        if col not in ocols:
            conn.execute("ALTER TABLE orders ADD COLUMN %s TEXT DEFAULT %s" % (col, dflt))
    conn.commit()
    conn.close()
