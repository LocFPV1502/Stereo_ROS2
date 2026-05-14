#!/usr/bin/env python3

import argparse
import os
import sqlite3
from datetime import datetime
from pathlib import Path
from urllib.parse import quote


def quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def human_size_mb(size_bytes: int) -> float:
    return size_bytes / (1024.0 * 1024.0)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read-only checker for RTAB-Map sqlite database."
    )
    parser.add_argument(
        "--db",
        default="~/.ros/rtabmap_stereo_mapping.db",
        help="Path to RTAB-Map database file.",
    )
    args = parser.parse_args()

    db_path = Path(os.path.expanduser(args.db)).resolve()

    print("========== RTAB-Map Database Check ==========")
    print(f"path: {db_path}")

    if not db_path.exists():
        print("[ERROR] Database file does not exist.")
        return 1

    if not db_path.is_file():
        print("[ERROR] Path exists but is not a file.")
        return 1

    stat = db_path.stat()
    modified = datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S")

    print(f"size: {human_size_mb(stat.st_size):.3f} MB")
    print(f"modified: {modified}")

    uri = "file:" + quote(str(db_path), safe="/:") + "?mode=ro"

    try:
        conn = sqlite3.connect(uri, uri=True)
    except Exception as exc:
        print(f"[ERROR] Could not open database read-only with sqlite3: {exc}")
        return 1

    try:
        cur = conn.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
        tables = [row[0] for row in cur.fetchall()]

        print("")
        print("sqlite open: OK")
        print(f"tables: {len(tables)}")

        if not tables:
            print("[WARN] Database opened but no tables were found.")
            return 0

        print("")
        print("Table list:")
        for table in tables:
            print(f"  - {table}")

        print("")
        print("Useful row counts:")

        interesting = []
        for table in tables:
            low = table.lower()
            if (
                "node" in low
                or "signature" in low
                or low == "data"
                or low == "link"
                or low == "map"
                or "statistics" in low
            ):
                interesting.append(table)

        if not interesting:
            interesting = tables[:8]

        for table in interesting:
            try:
                cur.execute(f"SELECT COUNT(*) FROM {quote_identifier(table)};")
                count = cur.fetchone()[0]
                print(f"  {table}: {count}")
            except Exception as exc:
                print(f"  {table}: could not count rows ({exc})")

    except Exception as exc:
        print(f"[ERROR] sqlite query failed: {exc}")
        return 1
    finally:
        conn.close()

    print("============================================")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
