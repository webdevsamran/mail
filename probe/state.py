"""state.py DB: what the mailbox holds, on one line: the messages in the Inbox,
in Archive and in Trash, the unread and starred ones, and the changes that wait
for the server, by kind. With --last also the newest change and its subject."""
import json, sqlite3, sys
con = sqlite3.connect(sys.argv[1])
folder = {role: id for role, id in con.execute("select role, id from folders where role is not null")}
one = lambda sql, *a: con.execute(sql, a).fetchone()[0] or 0
state = {role: one("select count(*) from messages where folder_id = ?", folder[role]) for role in ("inbox", "archive", "trash")}
state["unread"] = one("select sum(is_read = 0) from messages")
state["starred"] = one("select sum(is_starred = 1) from messages")
state["waiting"] = dict(con.execute("select kind, count(*) from pending_actions group by 1 order by 1"))
if "--last" in sys.argv:
    row = con.execute("select a.kind, a.state, coalesce(m.subject, t.subject) from pending_actions a left join messages m on m.id = a.message_id"
                      " left join messages t on t.thread_id = a.thread_id order by a.id desc limit 1").fetchone()
    state["last"] = list(row) if row else None
print(json.dumps(state))
