"""Command line. Run `python -m app.cli --help`."""

import argparse
from pathlib import Path

from sqlalchemy import text

from app.db.setup import connect, init_db
from app.ingestion.importer import import_statement
from app.portal_check import PortalUnavailable, check_portal


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-db", help="create the tables and SQL rules")
    importing = commands.add_parser("import", help="import statement PDFs")
    importing.add_argument("pdfs", nargs="+", type=Path)
    commands.add_parser("exceptions", help="list what needs review")
    checking = commands.add_parser("check-portal", help="compare the rewards portal with the cashback due")
    checking.add_argument("--url", default="http://127.0.0.1:8001")
    checking.add_argument("--evidence", type=Path, default=Path("evidence"), help="folder for screenshots")
    args = parser.parse_args()
    engine = connect()

    if args.command == "init-db":
        init_db(engine)
        print("Database ready")
        return 0

    if args.command == "import":
        rejected = 0
        for path in args.pdfs:
            outcome = import_statement(engine, path.read_bytes(), path.name)
            rejected += outcome.status == "rejected"
            print(f"{path.name}: {outcome.status} ({outcome.detail})")
        return 1 if rejected else 0

    if args.command == "check-portal":
        try:
            checks = check_portal(engine, args.url, args.evidence)
        except PortalUnavailable as error:
            print(f"Stopped: {error}")
            return 2
        failed = [check for check in checks if check.outcome != "match"]
        for check in failed:
            difference = "" if check.difference is None else f", difference {check.difference:+}"
            print(
                f"{check.card_ref} {check.period_start:%b %Y} {check.outcome}: expected {check.expected}, "
                f"portal shows {check.shown_text or 'nothing'}{difference}, see {args.evidence / check.screenshot}"
            )
        print(f"{len(checks)} checked, {len(failed)} failed")
        return 1 if failed else 0

    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT * FROM exceptions ORDER BY card_ref, period_start, type, reference")
        ).all()
    for row in rows:
        found = f"{row.card_ref} {row.period_start:%b %Y} {row.type}"
        if row.type == "cashback_mismatch":
            print(f"{found}: expected {row.expected}, paid {row.paid}, difference {row.difference:+}")
        else:
            print(f"{found}: {row.reference}")
    print(f"{len(rows)} exceptions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
