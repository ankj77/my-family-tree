#!/usr/bin/env python3
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend import db


def migrate(cur):
    cur.execute("SELECT 1 FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                "AND TABLE_NAME = 'families' AND COLUMN_NAME = 'nickname'")
    if cur.fetchone():
        return False
    cur.execute("ALTER TABLE families ADD COLUMN nickname VARCHAR(100) NULL AFTER known_as_id")
    return True


def main() -> int:
    print("added families.nickname" if migrate(db.connect().cursor()) else "already migrated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
