"""M0.1 regression adapter; app code must never import mock_state.

Registers in-memory `app.store` and `app.store.mock_state` shims in sys.modules
so the unmodified M0.1 test suite (`tests/test_m0_contract.py`) continues to
resolve its original imports after `backend/app/store/` was removed in M0.2.
"""

from __future__ import annotations

import sys
import types

from app.dependencies import get_repository
from app.domain.models import Assignment, Shift, Volunteer


class _LegacyStoreAdapter:
    @property
    def shifts(self) -> list[Shift]:
        return get_repository().list_shifts()

    @property
    def volunteers(self) -> list[Volunteer]:
        return get_repository().list_volunteers()

    @property
    def assignments(self) -> list[Assignment]:
        return get_repository().list_assignments()

    def assignments_for_shift(self, shift_id: str) -> list[Assignment]:
        return get_repository().list_assignments(shift_id=shift_id)


def _install_legacy_mock_state_shim() -> None:
    if "app.store.mock_state" in sys.modules:
        return
    store_pkg = types.ModuleType("app.store")
    mock_state_mod = types.ModuleType("app.store.mock_state")
    mock_state_mod.store = _LegacyStoreAdapter()  # type: ignore[attr-defined]
    mock_state_mod.covers = lambda vol, shift: vol.is_available_for(shift)  # type: ignore[attr-defined]
    mock_state_mod.overlaps = lambda a, b: a.overlaps(b)  # type: ignore[attr-defined]
    sys.modules["app.store"] = store_pkg
    sys.modules["app.store.mock_state"] = mock_state_mod


_install_legacy_mock_state_shim()
