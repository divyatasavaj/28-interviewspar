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
    parser.add_argument("--client-preview", action="store_true", help="Use a separate small client sample in interviewspar_demo_client, preserving the existing demo workspace.")
    parser.add_argument("--include-edge-cases", action="store_true", help="Include exhaustive dispute/refund/correction fixtures for disposable QA workspaces.")
    args = parser.parse_args()
    if args.client_preview and args.include_edge_cases:
        parser.error("The client preview uses the simple hiring story; omit --include-edge-cases.")
    uri, database = demo_settings()
    if args.client_preview:
        database = "interviewspar_demo_client"
    fixtures = STATE / ("client_files" if args.client_preview else "files")
    os.environ.update(environment(uri, database, runner=False))
    from app.database import get_db, init_db, client
    try:
        init_db()
        manifest = seed_demo(get_db(), reset=args.reset_data, fixtures_dir=fixtures, refresh_logins=args.refresh_logins, include_edge_cases=args.include_edge_cases)
        print("Demo data ready in " + manifest["database"])
        for role, account in manifest["accounts"].items():
            print(role + ": " + account["email"])
        print("All demo passwords: " + DEMO_PASSWORD)
        print("Sample files and account links: " + str(fixtures))
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, ValueError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
