"""Populate only a reserved demo database; normal application records are untouched."""
import argparse
import os
from pathlib import Path
import sys

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from app.demo_data import DEMO_PASSWORD, seed_demo
from app.demo_data.runtime import STATE, demo_settings, environment


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset-data", action="store_true", help="Restore the dedicated marked demo database, removing its test edits.")
    parser.add_argument("--refresh-logins", action="store_true", help="Restore simple demo login credentials without deleting any practice or recruitment data; revoke existing demo sessions.")
    args = parser.parse_args()
    uri, database = demo_settings()
    os.environ.update(environment(uri, database, runner=False))
    from app.database import get_db, init_db, client
    try:
        init_db()
        manifest = seed_demo(get_db(), reset=args.reset_data, fixtures_dir=STATE / "files", refresh_logins=args.refresh_logins)
        print("Demo data ready in " + manifest["database"])
        for role, account in manifest["accounts"].items():
            print(role + ": " + account["email"])
        print("All demo passwords: " + DEMO_PASSWORD)
        print("Sample files and account links: " + str(STATE / "files"))
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, ValueError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
