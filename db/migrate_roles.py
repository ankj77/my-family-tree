#!/usr/bin/env python3
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend import db


def migrate(cur):
    cur.execute("DELETE FROM role_grants WHERE scope='branch'")
    removed = cur.rowcount
    graph, grants = db.load_graph(cur)
    holders = {g["person_id"] for g in grants}
    added = 0
    for pid in sorted(graph.account_ids - holders):
        family_id = graph.home_family(pid)
        if family_id is not None:
            cur.execute("INSERT INTO role_grants (person_id, scope, scope_id) VALUES (%s, 'family', %s)", (pid, family_id))
            cur.execute("INSERT INTO change_log (actor_id, person_id, action, after_json) VALUES ('system', %s, "
                        "'role_grant', %s)", (pid, json.dumps({"scope": "family", "scope_id": family_id})))
            added += 1
    cur.connection.commit()
    cur.execute("ALTER TABLE role_grants MODIFY scope ENUM('global','family','reader') NOT NULL")
    return removed, added


def main() -> int:
    removed, added = migrate(db.connect().cursor())
    print("removed %d node admin roles; made %d logins family admin" % (removed, added))
    return 0


if __name__ == "__main__":
    sys.exit(main())
