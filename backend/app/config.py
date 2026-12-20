"""Runtime configuration, APP_MODE settings, and demo seed accounts."""

import os
from dataclasses import dataclass
from typing import Optional

from app.domain.models import Role

BACKEND_HOST = "0.0.0.0"
BACKEND_PORT = 8000
FRONTEND_PORT = 5173
DEFAULT_LATE_MINUTES = 15
API_PREFIX = "/api/v1"

APP_MODE_DEMO = "demo"
APP_MODE_CLEAN = "clean"


def get_app_mode() -> str:
    """Return normalized runtime mode: 'clean' if exact match, else 'demo'."""
    raw = os.environ.get("APP_MODE", APP_MODE_DEMO).strip().lower()
    return APP_MODE_CLEAN if raw == APP_MODE_CLEAN else APP_MODE_DEMO


def is_demo_mode() -> bool:
    """Return True when runtime APP_MODE is 'demo' (the default)."""
    return get_app_mode() == APP_MODE_DEMO


@dataclass(frozen=True)
class DemoAccount:
    username: str
    password: str
    role: Role
    display_name: str
    volunteer_id: Optional[str]
    static_token: str


DEMO_ACCOUNTS: tuple[DemoAccount, ...] = (
    DemoAccount(
        username="organizer",
        password="organizer123",
        role=Role.ORGANIZER,
        display_name="Event Organizer",
        volunteer_id=None,
        static_token="demo-organizer-token",
    ),
    DemoAccount(
        username="coordinator",
        password="coordinator123",
        role=Role.COORDINATOR,
        display_name="Shift Coordinator",
        volunteer_id=None,
        static_token="demo-coordinator-token",
    ),
    DemoAccount(
        username="volunteer",
        password="volunteer123",
        role=Role.VOLUNTEER,
        display_name="Gheorghe Railean",
        volunteer_id="v_001",
        static_token="demo-volunteer-token",
    ),
    DemoAccount(
        username="admin",
        password="admin123",
        role=Role.ADMIN,
        display_name="Platform Admin",
        volunteer_id=None,
        static_token="demo-admin-token",
    ),
)

ACCOUNTS_BY_USERNAME: dict[str, DemoAccount] = {
    acc.username: acc for acc in DEMO_ACCOUNTS
}

STATIC_TOKENS: dict[str, DemoAccount] = {
    acc.static_token: acc for acc in DEMO_ACCOUNTS
}
