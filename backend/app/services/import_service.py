"""Import orchestration service (CsvParserPort + StoragePort)."""

from __future__ import annotations

from typing import Any, Callable, Optional

from app.domain.models import DayCode, ImportReport, ImportWarning, ShiftsImportResult
from app.repositories.port import StoragePort
from app.services.ports import CsvParserPort


class ImportService:
    """Implements ImportServicePort and persists imported data through StoragePort."""

    def __init__(
        self,
        repo: StoragePort,
        parser: CsvParserPort,
        on_volunteers_imported: Optional[Callable[[], Any]] = None,
    ) -> None:
        self._repo = repo
        self._parser = parser
        self._on_volunteers_imported = on_volunteers_imported

    def import_shifts(self, content: bytes) -> ShiftsImportResult:
        parsed = self._parser.parse_shifts(content)
        self._repo.replace_shifts(parsed.shifts)
        self._repo.replace_assignments([])
        return ShiftsImportResult(
            shifts_count=len(parsed.shifts),
            event_days=parsed.event_days,
            warnings=list(parsed.warnings),
        )

    def import_volunteers(self, content: bytes) -> ImportReport:
        event_days = self._repo.get_event_days()
        extra_warnings: list[ImportWarning] = []
        if not event_days:
            event_days = (DayCode.SAT, DayCode.SUN)
            extra_warnings.append(
                ImportWarning(
                    source="volunteers",
                    row_number=None,
                    code="DEFAULT_EVENT_DAYS",
                    message="No shifts are loaded yet; defaulted event days to Saturday and Sunday.",
                )
            )
        parsed = self._parser.parse_volunteers(content, event_days)
        self._repo.replace_volunteers(parsed.volunteers)
        self._repo.replace_assignments([])
        if self._on_volunteers_imported is not None:
            self._on_volunteers_imported()
        return ImportReport(
            shifts_count=len(self._repo.list_shifts()),
            raw_volunteer_rows=parsed.raw_rows,
            unique_volunteers=len(parsed.volunteers),
            merged_duplicate_groups=parsed.merged_duplicate_groups,
            duplicate_rows_removed=parsed.duplicate_rows_removed,
            availability_breakdown=dict(parsed.availability_breakdown),
            warnings=extra_warnings + list(parsed.warnings),
        )
