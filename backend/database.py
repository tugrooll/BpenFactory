import sqlite3
from pathlib import Path
from contextlib import contextmanager
DB_PATH=Path(__file__).resolve().parent.parent/'factory.db'
@contextmanager
def db():
    con=sqlite3.connect(DB_PATH,timeout=10); con.row_factory=sqlite3.Row
    try: yield con; con.commit()
    finally: con.close()
def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, event TEXT NOT NULL, machine_id TEXT, serial TEXT, details TEXT);
        CREATE TABLE IF NOT EXISTS maintenance(id INTEGER PRIMARY KEY AUTOINCREMENT, machine_id TEXT NOT NULL, description TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'REACTIVE', priority TEXT NOT NULL DEFAULT 'MEDIUM', status TEXT NOT NULL DEFAULT 'OPEN', created_at TEXT NOT NULL, closed_at TEXT, downtime_seconds REAL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS production_orders(id INTEGER PRIMARY KEY AUTOINCREMENT, order_no TEXT UNIQUE, product TEXT NOT NULL, target INTEGER NOT NULL, produced INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'CREATED', created_at TEXT NOT NULL, completed_at TEXT);
        CREATE TABLE IF NOT EXISTS products(serial TEXT PRIMARY KEY, batch TEXT, created_at TEXT, shipped_at TEXT, quality TEXT, components_json TEXT);
        CREATE TABLE IF NOT EXISTS telemetry(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, machine_id TEXT NOT NULL, state TEXT NOT NULL, temperature REAL, parts_total INTEGER, cycle_time REAL);
        CREATE TABLE IF NOT EXISTS machine_history(id INTEGER PRIMARY KEY AUTOINCREMENT, machine_id TEXT NOT NULL, state TEXT NOT NULL, started_at TEXT NOT NULL, ended_at TEXT, reason TEXT);
        CREATE TABLE IF NOT EXISTS inspections(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, serial TEXT, component TEXT, result TEXT, method TEXT, notes TEXT);
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE COLLATE NOCASE, password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'GUEST', active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
        """)
        # Lightweight migrations keep older student databases usable.
        existing = {row[1] for row in c.execute('PRAGMA table_info(products)').fetchall()}
        additions = {
            'defect_reason': 'TEXT',
            'inspection_confidence': 'REAL',
            'image_path': 'TEXT',
            'inspection_method': 'TEXT',
        }
        for name, kind in additions.items():
            if name not in existing:
                c.execute(f'ALTER TABLE products ADD COLUMN {name} {kind}')
def event(event,machine_id='',serial='',details='',ts=None):
    with db() as c: c.execute('INSERT INTO events(ts,event,machine_id,serial,details) VALUES(?,?,?,?,?)',(ts,event,machine_id,serial,details))
def rows(sql,args=()):
    with db() as c: return [dict(x) for x in c.execute(sql,args).fetchall()]
def one(sql,args=()):
    with db() as c:
        x=c.execute(sql,args).fetchone(); return dict(x) if x else None
def insert(sql,args=()):
    with db() as c: cur=c.execute(sql,args); return cur.lastrowid
def update(sql,args=()):
    with db() as c: cur=c.execute(sql,args); return cur.rowcount
