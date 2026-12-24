#!/usr/bin/env python3
"""Adds a stand-in IMAP account with some mail to the app's database, so the
list, the reader and the composer can open. The account points at a closed
local port and never connects.

Usage: seed.py DATABASE
"""
import sqlite3
import sys
import time

LINE = "paper window garden bridge silver"


def seed(db):
    db.execute(
        """INSERT INTO accounts (id, email, provider, auth_kind, username,
           incoming_host, incoming_port, smtp_host, smtp_port, created_at,
           mail_protocol, settings_json)
           VALUES (1, 'probe@example.test', 'generic', 'password', 'probe',
           '127.0.0.1', 993, '127.0.0.1', 587, 0, 'imap',
           '{"connection":{"incomingSecurity":"tls","smtpSecurity":"tls"}}')"""
    )
    db.execute("INSERT INTO folders (id, account_id, path, role) VALUES (1, 1, 'INBOX', 'inbox')")
    now = int(time.time())
    for n in range(1, 26):
        subject = f"Letter {n:02}"
        body = "\n\n".join([f"This is letter {n:02}."] + [LINE] * 12)
        when = now - 3600 * n
        db.execute(
            """INSERT INTO threads (id, account_id, subject_norm, unread_count,
               message_count, last_message_at, snippet)
               VALUES (?, 1, ?, 0, 1, ?, ?)""",
            (n, subject.lower(), when, LINE),
        )
        db.execute(
            """INSERT INTO messages (id, thread_id, account_id, folder_id, uid, message_id,
               subject, from_name, from_addr, date, is_read, snippet, body_state)
               VALUES (?, ?, 1, 1, ?, ?, ?, 'Robin Reader', 'robin@example.test', ?, 1, ?, 'cached')""",
            (n, n, n, f"letter-{n}@example.test", subject, when, LINE),
        )
        db.execute("INSERT INTO message_bodies (message_id, text_body) VALUES (?, ?)", (n, body))


if __name__ == "__main__":
    db = sqlite3.connect(sys.argv[1])
    print("sqlite", sqlite3.sqlite_version, "journal", db.execute("PRAGMA journal_mode").fetchone()[0])
    seed(db)
    db.commit()
    db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    for table in ("accounts", "folders", "threads", "messages", "message_bodies"):
        print(table, db.execute(f"SELECT count(*) FROM {table}").fetchone()[0])
    db.close()
