"""Однократные миграции SQLite. Все изменения версии фиксируются вместе."""
import sqlite3
from contextlib import closing

from common import ROOT, now


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def script(db, name):
    # executescript сделал бы неявный COMMIT посреди обновления.
    statement = ""
    for line in (ROOT / name).read_text(encoding="utf-8").splitlines(True):
        statement += line
        if sqlite3.complete_statement(statement):
            db.execute(statement)
            statement = ""
    if statement.strip():
        raise ValueError(f"Незавершённый запрос в {name}")


def initialize(path):
    with closing(connect(path)) as db, db:
        # При перестроении service ссылки проверяются целиком перед COMMIT.
        db.execute("PRAGMA foreign_keys = OFF")
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > 2:
            raise RuntimeError("Эта база создана более новой версией приложения.")
        if version < 1:
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='users'").fetchone():
                script(db, "migrations/001_legacy.sql")
            script(db, "schema.sql")
            db.execute("PRAGMA user_version = 1")
        if version < 2:
            db.create_function("migration_time", 0, lambda: now().isoformat())
            script(db, "migrations/002_seed.sql")
            db.execute("PRAGMA user_version = 2")
        if db.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("Нарушены связи в БД. Миграция отменена.")
