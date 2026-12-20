#!/usr/bin/env python3
"""Deterministic offline SQLite seed CLI for the Volunteer Event Coordinator.

Populates a SQLite database through real application services without requiring
network access, external DB servers, or prebuilt binary database downloads.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional, Sequence

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.repositories.sqlite_repo import SQLiteRepository  # noqa: E402
from app.services.import_service import ImportService  # noqa: E402
from app.services.parser.csv_parser import CsvParser  # noqa: E402
from app.services.scheduler import SchedulerService  # noqa: E402
from app.v3_accounts.service import V3AccountsService  # noqa: E402
from app.v3_accounts.store import V3AccountsStore  # noqa: E402
from app.v3_events.store import V3EventsStore  # noqa: E402

DEFAULT_DB_PATH = BACKEND_DIR / "data" / "event.db"


def seed_database(
    db_path: str | Path,
    *,
    shifts_csv: Optional[str | Path] = None,
    volunteers_csv: Optional[str | Path] = None,
    auto_assign: bool = False,
    reset: bool = False,
) -> dict[str, Any]:
    """Seed a SQLite database offline using real repositories and services."""
    if (shifts_csv is None) != (volunteers_csv is None):
        raise ValueError(
            "Both --shifts-csv and --volunteers-csv must be provided together."
        )

    resolved_db: str | Path = (
        ":memory:" if str(db_path) == ":memory:" else Path(db_path).expanduser().resolve()
    )
    source = "csv" if shifts_csv is not None else "fixtures"

    with SQLiteRepository(db_path=resolved_db, seed_fixtures_if_empty=False) as repo:
        accounts_store = V3AccountsStore(repo, seed_demo_accounts=True)
        accounts_service = V3AccountsService(accounts_store)
        V3EventsStore(repo, seed_demo_staff=True)

        existing_shifts = len(repo.list_shifts())
        existing_volunteers = len(repo.list_volunteers())
        if (existing_shifts > 0 or existing_volunteers > 0) and not reset:
            return {
                "status": "skipped_non_empty",
                "db_path": str(resolved_db),
                "source": source,
                "auto_assigned": False,
                "shifts_count": existing_shifts,
                "volunteers_count": existing_volunteers,
                "assignments_count": len(repo.list_assignments()),
            }

        if shifts_csv is not None and volunteers_csv is not None:
            shifts_bytes = Path(shifts_csv).expanduser().read_bytes()
            volunteers_bytes = Path(volunteers_csv).expanduser().read_bytes()
            import_service = ImportService(
                repo,
                CsvParser(),
                on_volunteers_imported=accounts_service.reconcile_imported_volunteers,
            )
            import_service.import_shifts(shifts_bytes)
            import_service.import_volunteers(volunteers_bytes)
        else:
            repo.reset_to_fixtures()
            accounts_service.reconcile_active_event_volunteers()

        if auto_assign:
            SchedulerService(repo).auto_assign(reset_existing=True)

        return {
            "status": "seeded",
            "db_path": str(resolved_db),
            "source": source,
            "auto_assigned": bool(auto_assign),
            "shifts_count": len(repo.list_shifts()),
            "volunteers_count": len(repo.list_volunteers()),
            "assignments_count": len(repo.list_assignments()),
        }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Deterministically seed a Volunteer Event Coordinator SQLite database offline."
    )
    parser.add_argument(
        "--db",
        default=str(DEFAULT_DB_PATH),
        help=f"Target SQLite DB path (default: {DEFAULT_DB_PATH}).",
    )
    parser.add_argument(
        "--shifts-csv",
        default=None,
        help="Optional path to shifts CSV (must be used together with --volunteers-csv).",
    )
    parser.add_argument(
        "--volunteers-csv",
        default=None,
        help="Optional path to volunteers CSV (must be used together with --shifts-csv).",
    )
    parser.add_argument(
        "--auto-assign",
        action="store_true",
        help="Run the deterministic scheduler auto-assign after seeding.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Overwrite existing shifts/volunteers instead of skipping a non-empty DB.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    summary = seed_database(
        args.db,
        shifts_csv=args.shifts_csv,
        volunteers_csv=args.volunteers_csv,
        auto_assign=args.auto_assign,
        reset=args.reset,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
