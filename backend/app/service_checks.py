"""Read-only service probes, independent of app credentials and database selection."""

from pymongo import timeout
from pymongo.errors import PyMongoError


def database_ready(db):
    try:
        with timeout(3):
            db.command("ping")
            hello = db.client.admin.command("hello")
        if not hello.get("setName") and hello.get("msg") != "isdbgrid":
            return (
                False,
                "MongoDB needs a replica set for booking and recruitment transactions.",
            )
        if (
            not hello.get("isWritablePrimary", hello.get("ismaster", False))
            and hello.get("msg") != "isdbgrid"
        ):
            return False, "MongoDB has no writable primary."
        return True, "Database reachable; transactional recruitment is available."
    except (PyMongoError, OSError):
        return (
            False,
            "Database unavailable. Check the configured address, access and replica-set status.",
        )
