# Backend Inter-Module Contracts (M0.2)

After M0.2 merges into `main`, backend contributors work in parallel across 4 isolated branches against frozen domain models, repository/service protocols, and routers.

## Branch & File Ownership

| Branch | Owned Files | Purpose |
| --- | --- | --- |
| `feat/be-parser` | `backend/app/services/parser/*`, `backend/app/services/import_service.py` | Full CSV & `Disponibilitate` parser + import orchestration |
| `feat/be-sqlite` | `backend/app/repositories/sqlite_repo.py` (new) | SQLite implementation of `StoragePort` |
| `feat/be-scheduler` | `backend/app/services/scheduler.py` | MRV/constraint-based auto-assignment & manual assignment rules |
| `feat/be-checkin-views` | `backend/app/services/checkin.py`, `backend/app/services/schedule_view.py` | Check-in hours tracking & read-model views without PII |

## Frozen Files (Do Not Modify in Feature Branches)

- `backend/app/domain/` (`models.py`, `errors.py`) — pure Python stdlib only (no FastAPI/Pydantic/SQLite)
- `backend/app/repositories/port.py` (`StoragePort`)
- `backend/app/services/ports.py` (all 6 service `Protocol` interfaces)
- `backend/app/routers/*` (thin HTTP layer; never imports `app.repositories`)
- `backend/app/dependencies.py` (edited only by the integration lead)

## Switching from `InMemoryRepository` to `SQLiteRepository`

In `backend/app/dependencies.py`, change 3 lines:

```python
from app.repositories.sqlite_repo import SQLiteRepository
# Replace `_repo = InMemoryRepository()` with:
_repo: StoragePort = SQLiteRepository("data/app.db")
```

All services, routers, and error handlers remain unchanged.

## Error Hierarchy (`backend/app/domain/errors.py`)

Services and repositories raise `DomainError` subclasses only (never `HTTPException`).
`backend/app/errors.py` registers a global FastAPI handler mapping every `DomainError` to `{ "error": { "code", "message", "details" } }`:

- `InvalidCsvError` -> `400 INVALID_CSV`
- `UnauthorizedError` -> `401 UNAUTHORIZED`
- `InvalidCredentialsError` -> `401 INVALID_CREDENTIALS`
- `ForbiddenError` -> `403 FORBIDDEN`
- `NotFoundError` -> `404 NOT_FOUND`
  - `ShiftNotFoundError` -> `404 SHIFT_NOT_FOUND`
  - `VolunteerNotFoundError` -> `404 VOLUNTEER_NOT_FOUND`
  - `AssignmentNotFoundError` -> `404 ASSIGNMENT_NOT_FOUND`
- `AlreadyAssignedError` -> `409 ALREADY_ASSIGNED`
- `ShiftFullError` -> `409 SHIFT_FULL`
- `ShiftOverlapError` -> `409 SHIFT_OVERLAP`
- `NotAvailableError` -> `422 NOT_AVAILABLE`
- `ValidationDomainError` -> `422 VALIDATION_ERROR`

## M0.1 Test Regression Shim

`backend/tests/conftest.py` registers a test-only `app.store.mock_state` shim in `sys.modules` so the unmodified M0.1 contract suite (`tests/test_m0_contract.py`) keeps passing after `backend/app/store/` was removed. Application code in `backend/app/` must never import `mock_state` or `app.store` (enforced by AST checks in `tests/test_m02_architecture.py`).
