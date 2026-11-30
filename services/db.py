import sqlite3, os

DB_PATH = "data/uc.db"

def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    os.makedirs("data", exist_ok=True)
    with get_conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS topic_history (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                subject   TEXT,
                topic     TEXT,
                studied_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS question_history (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                topic             TEXT,
                question_text     TEXT,
                answered_correctly INTEGER,
                difficulty        TEXT,
                time_taken_ms     INTEGER,
                hint_used         INTEGER,
                created_at        DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS matches (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                user_score       INTEGER,
                ai_score         INTEGER,
                ai_difficulty    TEXT,
                duration_seconds INTEGER,
                played_at        DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS generated_content (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                topic      TEXT UNIQUE,
                article    TEXT,       -- stored as JSON string
                questions  TEXT,       -- stored as JSON string
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            );
        """)