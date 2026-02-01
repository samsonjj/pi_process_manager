import sqlite3
from contextlib import contextmanager
from flask import g, current_app


def get_db():
    """Get database connection for current request."""
    if 'db' not in g:
        g.db = sqlite3.connect(
            current_app.config['DATABASE_PATH'],
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(e=None):
    """Close database connection."""
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db(app=None):
    """Initialize the database with schema."""
    if app:
        db_path = app.config['DATABASE_PATH']
    else:
        db_path = current_app.config['DATABASE_PATH']

    conn = sqlite3.connect(db_path)
    conn.executescript('''
        CREATE TABLE IF NOT EXISTS packages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            script_path TEXT NOT NULL,
            description TEXT,
            auto_restart BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS processes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            package_id INTEGER NOT NULL,
            pid INTEGER,
            status TEXT DEFAULT 'stopped',
            started_at TIMESTAMP,
            stopped_at TIMESTAMP,
            FOREIGN KEY (package_id) REFERENCES packages(id) ON DELETE CASCADE
        );

        CREATE INDEX IF NOT EXISTS idx_processes_package_id ON processes(package_id);
        CREATE INDEX IF NOT EXISTS idx_processes_status ON processes(status);
    ''')
    conn.commit()
    conn.close()


@contextmanager
def get_db_connection(db_path):
    """Context manager for database connections outside Flask context."""
    conn = sqlite3.connect(db_path, detect_types=sqlite3.PARSE_DECLTYPES)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()
