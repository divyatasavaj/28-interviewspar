"""Trusted operator CLI; never exposed by signup or an HTTP endpoint.

From backend: python scripts/recruitment_admin.py user@example.com --grant
"""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.database import get_db
from app.recruitment.core import audit, gate_resources, transact


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--grant", action="store_true")
    action.add_argument("--revoke", action="store_true")
    args = parser.parse_args()
    db = get_db()
    account = db.users.find_one({"email": args.email.strip().lower()})
    if not account:
        raise SystemExit("Create the account through normal signup first.")
    def update(session):
        gate_resources(db, ["administrator:"+str(account["_id"])], session)
        db.users.update_one({"_id": account["_id"]}, {"$set": {"recruitment_admin": args.grant}}, session=session)
        audit(db, {"_id":"trusted-operator-cli"}, "administrator_granted" if args.grant else "administrator_revoked",
              str(account["_id"]), session=session)
    transact(db, update)
    print("Recruitment administrator access updated.")


if __name__ == "__main__":
    main()
