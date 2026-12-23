"""Command line. Without arguments it opens the app."""
from __future__ import annotations

import argparse
import logging
import os
import sys
import tempfile
from logging.handlers import RotatingFileHandler
from pathlib import Path


def _log_to_file() -> None:
    from .files import app_home

    folder = app_home() / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(folder / "seyf.log", maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])
    for noisy in ("httpx", "httpcore", "botocore", "boto3", "urllib3"):  # they print addresses
        logging.getLogger(noisy).setLevel(logging.WARNING)


def _run_due() -> int:
    from . import engine
    from .projects import load_projects

    failed = []
    for project in load_projects():
        if not project.scheduled:
            continue
        outcome = engine.run_backup(project)
        if outcome.result in ("failed", "partial"):
            failed.append((project.name, outcome.message))
        elif outcome.losses:
            failed.append((project.name, "Data disappeared since an earlier backup. " + outcome.losses[0]))
        elif outcome.result == "nothing-due":
            try:
                report = engine.recheck_if_due(project)
                if report and not report.ok:
                    failed.append((project.name, "The newest backup is damaged. " + report.problems[0]))
            except Exception as exc:
                logging.getLogger("seyf").exception("Weekly check failed")
                failed.append((project.name, engine.friendly(exc)))
    if failed:
        from .ui.app import notify

        notify(f"Backup problem: {failed[0][0]}", failed[0][1])
    return 1 if failed else 0


def _status() -> int:
    from .projects import load_projects
    from .viewmodel import describe

    for project in load_projects():
        view = describe(project)
        print(f"{project.name}: {view['status']['title']} {view['status']['detail']}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="seyf", description="Encrypted backups of your database and files.")
    sub = parser.add_subparsers(dest="command")
    run = sub.add_parser("run", help="make a backup now")
    run.add_argument("--due", action="store_true", help="only the backups that are due (used by Windows)")
    sub.add_parser("status", help="show how each project is doing")
    sub.add_parser("demo", help="open the app with made-up data")
    args = parser.parse_args()

    if args.command == "demo":
        os.environ.setdefault("SEYF_HOME", str(Path(tempfile.gettempdir()) / "seyf-demo"))
        os.environ["SEYF_SECRETS"] = "memory"
    _log_to_file()
    if args.command == "run":
        if args.due:
            return _run_due()
        from . import engine
        from .projects import load_projects

        results = [engine.run_backup(p, manual=True, progress=lambda s, d, t: print(f"\r{s} {d or ''}   ", end=""))
                   for p in load_projects()]
        for r in results:
            print(f"\n{r.result} {r.message}")
        return 0 if all(r.result == "complete" for r in results) else 1
    if args.command == "status":
        return _status()
    from .ui.app import run_app

    return run_app(demo=args.command == "demo")


if __name__ == "__main__":
    sys.exit(main())
