"""Small SQLite persistence layer for encrypted chat messages."""

import sqlite3
from pathlib import Path


DATABASE_PATH = Path(__file__).resolve().parent / "chat.db"


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DATABASE_PATH, timeout=5)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database() -> None:
    """Create the database schema when the chat application starts."""
    with _connect() as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender TEXT NOT NULL,
                recipient TEXT NOT NULL,
                ciphertext TEXT NOT NULL,
                signature TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                is_demo INTEGER NOT NULL DEFAULT 0,
                source_message_id INTEGER,
                FOREIGN KEY (source_message_id) REFERENCES messages (id)
            )
            """
        )


def save_message(
    sender: str,
    recipient: str,
    ciphertext: str,
    signature: str,
    timestamp: str,
    *,
    is_demo: bool = False,
    source_message_id: int | None = None,
) -> int:
    # Only encrypted content and its signature are stored; plaintext is never
    # passed to this persistence function.
    with _connect() as connection:
        cursor = connection.execute(
            """
            INSERT INTO messages (
                sender, recipient, ciphertext, signature, timestamp,
                is_demo, source_message_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sender,
                recipient,
                ciphertext,
                signature,
                timestamp,
                int(is_demo),
                source_message_id,
            ),
        )
        return int(cursor.lastrowid)


def get_conversation(user: str, other_user: str) -> list[dict]:
    with _connect() as connection:
        rows = connection.execute(
            """
            SELECT id, sender, recipient, timestamp, is_demo, source_message_id
            FROM messages
            WHERE (sender = ? AND recipient = ?)
               OR (sender = ? AND recipient = ?)
            ORDER BY id ASC
            """,
            (user, other_user, other_user, user),
        ).fetchall()
    return [dict(row) for row in rows]


def get_message(message_id: int) -> dict | None:
    with _connect() as connection:
        row = connection.execute(
            """
            SELECT id, sender, recipient, ciphertext, signature, timestamp,
                   is_demo, source_message_id
            FROM messages
            WHERE id = ?
            """,
            (message_id,),
        ).fetchone()
    return dict(row) if row else None
