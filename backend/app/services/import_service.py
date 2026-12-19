"""Import orchestration service (CsvParserPort + StoragePort).

In M0.2, imports validate and summarize CSV payloads without mutating stored
fixtures, preserving M0.1 behavior.
"""

from __future__ import annotations

from app.domain.models import ImportReport, ShiftsImportResult
from app.repositories.port import StoragePort
from app.services.ports import CsvParserPort


class ImportService:
    """Implements ImportServicePort without mutating repository state in M0."""

    def __init__(self, repo: StoragePort, parser: CsvParserPort) -> None:
        self._repo = repo
        self._parser = parser

    def import_shifts(self, content: bytes) -> ShiftsImportResult:
        parsed = self._parser.parse_shifts(content)
        missing_id = any(w.code == "MISSING_ID_COLUMN" for w in parsed.warnings)
        shifts_count = len(self._repo.list_shifts()) if missing_id else len(parsed.shifts)
        event_days = parsed.event_days or self._repo.get_event_days()
        return ShiftsImportResult(
            shifts_count=shifts_count,
            event_days=event_days,
            warnings=list(parsed.warnings),
        )

    def import_volunteers(self, content: bytes) -> ImportReport:
        event_days = self._repo.get_event_days()
        parsed = self._parser.parse_volunteers(content, event_days)
        return ImportReport(
            shifts_count=len(self._repo.list_shifts()),
            raw_volunteer_rows=parsed.raw_rows,
            unique_volunteers=len(parsed.volunteers),
            merged_duplicate_groups=parsed.merged_duplicate_groups,
            duplicate_rows_removed=parsed.duplicate_rows_removed,
            availability_breakdown=dict(parsed.availability_breakdown),
            warnings=list(parsed.warnings),
        )
