"""FastAPI entry point for the Volunteer Event Coordinator API."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import API_PREFIX
from app.errors import register_exception_handlers
from app.routers import auth, checkin, dev, imports, schedule, shifts, system, volunteers
# M2 Organizer
from app.routers import m2_organizer
# M2 Live
from app.routers import m2_live
# V3 Accounts
from app.routers import v3_accounts
# V3 Events
from app.dependencies import get_security_service, get_v3_events_store
from app.routers import v3_events
from app.v3_events.middleware import EventScopeMiddleware
# V3 W2 Governance
from app.routers import v3_governance
# V3 W2 Trainings & Reminders
from app.routers import v3_trainings
# V3 W3 Maps & Profiles
from app.routers import v3_maps_profiles
# V3 W3 Community
from app.routers import v3_community
# V4 Email Outbox & SMTP
from app.routers import v4_email

app = FastAPI(
    title="Volunteer Event Coordinator API",
    version="3.0.0",
    description="Persistent SQLite backend implementing the /api/v1 contract.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
# V3 Events
app.add_middleware(
    EventScopeMiddleware,
    get_store_dep=get_v3_events_store,
    get_security_dep=get_security_service,
)

register_exception_handlers(app)

app.include_router(auth.router, prefix=API_PREFIX)
app.include_router(imports.router, prefix=API_PREFIX)
app.include_router(volunteers.router, prefix=API_PREFIX)
app.include_router(shifts.router, prefix=API_PREFIX)
app.include_router(checkin.router, prefix=API_PREFIX)
app.include_router(schedule.router, prefix=API_PREFIX)
app.include_router(dev.router, prefix=API_PREFIX)
app.include_router(system.router, prefix=API_PREFIX)
# M2 Organizer
app.include_router(m2_organizer.router, prefix=API_PREFIX)
# M2 Live
app.include_router(m2_live.router, prefix=API_PREFIX)
# V3 Accounts
app.include_router(v3_accounts.router, prefix=API_PREFIX)
# V3 Events
app.include_router(v3_events.router, prefix=API_PREFIX)
# V3 W2 Governance
app.include_router(v3_governance.router, prefix=API_PREFIX)
# V3 W2 Trainings & Reminders
app.include_router(v3_trainings.router, prefix=API_PREFIX)
# V3 W3 Maps & Profiles
app.include_router(v3_maps_profiles.router, prefix=API_PREFIX)
# V3 W3 Community
app.include_router(v3_community.router, prefix=API_PREFIX)
# V4 Email Outbox & SMTP
app.include_router(v4_email.router, prefix=API_PREFIX)
