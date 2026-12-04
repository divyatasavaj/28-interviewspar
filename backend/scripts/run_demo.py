"""One-command persistent local demo with synthetic accounts and isolated data."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import time

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
import httpx
from app.demo_data import DEMO_PASSWORD, seed_demo
from app.demo_data.runtime import ROOT, STATE, demo_settings, ensure_mongo, environment, local_port, spawn, stop


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset-data", action="store_true", help="Restore original examples in this demo workspace only.")
    parser.add_argument("--refresh-logins", action="store_true", help="Restore the simple demo emails/passwords without deleting practice or recruitment data; existing demo sessions are revoked.")
    parser.add_argument("--without-runner", action="store_true", help="Disable even an already-configured local code runner.")
    parser.add_argument("--client-preview", action="store_true", help="Use a separate small client sample in interviewspar_demo_client, preserving the existing demo workspace.")
    parser.add_argument("--include-edge-cases", action="store_true", help="Include exhaustive dispute/refund/correction fixtures for disposable QA workspaces.")
    args = parser.parse_args()
    if args.client_preview and args.include_edge_cases:
        parser.error("The client preview uses the simple hiring story; omit --include-edge-cases.")
    uri, database = demo_settings()
    if args.client_preview:
        database = "interviewspar_demo_client"
    fixtures = STATE / ("client_files" if args.client_preview else "files")
    web_port, api_port = local_port(5174), local_port(8001)
    origin = f"http://127.0.0.1:{web_port}"
    env = environment(uri, database, origin, runner=not args.without_runner)
    os.environ.update(env)
    processes = []
    try:
        mongo = ensure_mongo(uri)
        if mongo is not None:
            processes.append(mongo)
        from app.database import get_db, init_db, client
        init_db()
        manifest = seed_demo(get_db(), reset=args.reset_data, fixtures_dir=fixtures, refresh_logins=args.refresh_logins, include_edge_cases=args.include_edge_cases)
        npm = shutil.which("npm")
        if not npm or not (ROOT / "frontend" / "node_modules" / "vite").exists():
            raise RuntimeError("Install frontend dependencies first: run npm ci inside frontend, then start this demo again.")
        env["API_PROXY_TARGET"] = f"http://127.0.0.1:{api_port}"
        with (STATE / "api.log").open("ab") as output:
            processes.append(spawn([sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(api_port), "--no-access-log"],
                                    cwd=BACKEND, env=env, stdout=output, stderr=output))
        with (STATE / "frontend.log").open("ab") as output:
            processes.append(spawn([npm, "run", "dev", "--", "--host", "127.0.0.1", "--port", str(web_port), "--strictPort"],
                                    cwd=ROOT / "frontend", env=env, stdout=output, stderr=output))
        with httpx.Client(timeout=2) as probe:
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                if any(process.poll() is not None for process in processes):
                    raise RuntimeError("A demo service stopped. Check backend/.demo/api.log or frontend.log.")
                try:
                    response = probe.get(origin + "/api/health")
                    if response.status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(.25)
            else:
                raise RuntimeError("Demo startup timed out. See backend/.demo logs.")
        print("\nLOCAL SAMPLE READY: " + origin + "/login", flush=True)
        print("Sign in with the role you want to review. Sign out before changing accounts.", flush=True)
        print("Fictional people, organizations and test transactions; no real money moves.", flush=True)
        print("Password for all demo accounts: " + DEMO_PASSWORD, flush=True)
        for role, account in manifest["accounts"].items():
            if role in {"student", "candidate", "interviewer", "company", "college", "admin"}:
                print("  " + role + " — " + account["name"] + ": " + account["email"], flush=True)
        print("Sample resume, job description and CSV: " + str(fixtures), flush=True)
        print("Verify demo email: " + origin + manifest["account_links"]["verify"]["path"], flush=True)
        print("Reset demo password: " + origin + manifest["account_links"]["reset"]["path"], flush=True)
        print("Ctrl+C stops services and KEEPS demo data. --reset-data restores the original examples.", flush=True)
        (STATE / "running.json").write_text(json.dumps({"origin": origin, "database": database,
            "api_port": api_port, "web_port": web_port, "pid": os.getpid()}, indent=2))
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            return 0
    finally:
        for process in reversed(processes):
            stop(process)
        if "client" in locals():
            client.close()
        (STATE / "running.json").unlink(missing_ok=True)
        print("Demo services stopped. Your demo data is saved for next time.", flush=True)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, ValueError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
