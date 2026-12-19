"""Comprehensive tests for V3 Wave 1 accounts, suspension, Variant A linking, and PII barrier."""

from __future__ import annotations

import ast
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from fastapi.testclient import TestClient

from app.dependencies import (
    get_checkin_service,
    get_import_service,
    get_schedule_view_service,
    get_scheduler_service,
    get_security_service,
    get_v3_accounts_service,
)
from app.domain.models import Role
from app.main import app
from app.repositories.sqlite_repo import SQLiteRepository
from app.services.checkin import CheckinService
from app.services.import_service import ImportService
from app.services.parser.csv_parser import CsvParser
from app.services.schedule_view import ScheduleViewService
from app.services.scheduler import SchedulerService
from app.services.security import SecurityService
from app.v3_accounts.service import V3AccountsService
from app.v3_accounts.store import V3AccountsStore, verify_password


@contextmanager
def _wired_client(
    db_path: Path | str = ":memory:",
    *,
    seed_fixtures_if_empty: bool = True,
) -> Iterator[tuple[TestClient, SQLiteRepository, V3AccountsStore, SecurityService]]:
    repo = SQLiteRepository(db_path=db_path, seed_fixtures_if_empty=seed_fixtures_if_empty)
    acc_store = V3AccountsStore(repo)
    acc_service = V3AccountsService(acc_store)
    security = SecurityService(repo, account_lookup=acc_store)
    import_svc = ImportService(
        repo,
        CsvParser(),
        on_volunteers_imported=acc_service.reconcile_imported_volunteers,
    )
    scheduler = SchedulerService(repo)
    checkin = CheckinService(repo)
    schedule_view = ScheduleViewService(repo, scheduler, security)

    app.dependency_overrides[get_security_service] = lambda: security
    app.dependency_overrides[get_import_service] = lambda: import_svc
    app.dependency_overrides[get_scheduler_service] = lambda: scheduler
    app.dependency_overrides[get_checkin_service] = lambda: checkin
    app.dependency_overrides[get_schedule_view_service] = lambda: schedule_view
    app.dependency_overrides[get_v3_accounts_service] = lambda: acc_service

    try:
        yield TestClient(app), repo, acc_store, security
    finally:
        app.dependency_overrides.clear()
        repo.close()


def _login(client: TestClient, username: str, password: str) -> str:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return res.json()["token"]


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_demo_admin_login_and_static_token(tmp_path: Path) -> None:
    with _wired_client(tmp_path / "admin_demo.db") as (client, _repo, _store, _sec):
        res = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "admin123"},
        )
        assert res.status_code == 200, res.text
        assert res.json()["user"]["role"] == "admin"
        assert res.json()["user"]["username"] == "admin"

        me = client.get("/api/v1/auth/me", headers=_auth(res.json()["token"]))
        assert me.status_code == 200
        assert me.json()["role"] == "admin"

        me_static = client.get("/api/v1/auth/me", headers=_auth("demo-admin-token"))
        assert me_static.status_code == 200
        assert me_static.json()["role"] == "admin"


def test_accounts_crud_pbkdf2_duplicates_and_no_hash_leak(tmp_path: Path) -> None:
    with _wired_client(tmp_path / "crud.db") as (client, repo, acc_store, _sec):
        admin_tok = _login(client, "admin", "admin123")

        # List seeded demo accounts (no password_hash leaked)
        list_res = client.get("/api/v1/admin/accounts", headers=_auth(admin_tok))
        assert list_res.status_code == 200, list_res.text
        assert "password_hash" not in list_res.text
        assert list_res.json()["total"] == 4
        assert {a["username"] for a in list_res.json()["items"]} == {
            "admin",
            "organizer",
            "coordinator",
            "volunteer",
        }

        # Create account (201)
        secret_pwd = "StrongPass!23"
        create_res = client.post(
            "/api/v1/admin/accounts",
            headers=_auth(admin_tok),
            json={
                "username": "maria.org",
                "password": secret_pwd,
                "role": "organizer",
                "display_name": "Maria Org",
                "email": "MARIA.ORG@Example.md",
                "phone": "069111222",
                "bio": "Lead event curator",
            },
        )
        assert create_res.status_code == 201, create_res.text
        assert "password_hash" not in create_res.text
        assert secret_pwd not in create_res.text
        acc = create_res.json()
        acc_id = acc["id"]
        assert acc["username"] == "maria.org"
        assert acc["email_norm"] == "maria.org@example.md"
        assert acc["phone_norm"] == "+37369111222"
        assert acc["status"] == "active"

        # DB stores salted PBKDF2 hash, never plaintext
        raw_row = repo._conn.execute(
            "SELECT password_hash FROM accounts WHERE id = ?",
            (acc_id,),
        ).fetchone()
        assert raw_row is not None
        stored_hash = str(raw_row["password_hash"])
        assert stored_hash.startswith("pbkdf2_sha256$100000$")
        assert secret_pwd not in stored_hash
        assert verify_password(secret_pwd, stored_hash) is True
        assert verify_password("wrong", stored_hash) is False

        # Duplicate username (case-insensitive) & duplicate email -> 409 ACCOUNT_EXISTS
        dup_user = client.post(
            "/api/v1/admin/accounts",
            headers=_auth(admin_tok),
            json={
                "username": "MARIA.ORG",
                "password": "password123",
                "role": "volunteer",
                "display_name": "Dup User",
            },
        )
        assert dup_user.status_code == 409
        assert dup_user.json()["error"]["code"] == "ACCOUNT_EXISTS"

        dup_email = client.post(
            "/api/v1/admin/accounts",
            headers=_auth(admin_tok),
            json={
                "username": "other.user",
                "password": "password123",
                "role": "volunteer",
                "display_name": "Dup Email",
                "email": "maria.org@example.md",
            },
        )
        assert dup_email.status_code == 409
        assert dup_email.json()["error"]["code"] == "ACCOUNT_EXISTS"

        # Filtering by role/status/search
        filtered = client.get(
            "/api/v1/admin/accounts",
            params={"role": "organizer", "status": "active", "search": "maria"},
            headers=_auth(admin_tok),
        )
        assert filtered.status_code == 200
        assert filtered.json()["total"] == 1
        assert filtered.json()["items"][0]["id"] == acc_id

        # PATCH profile
        patched = client.patch(
            f"/api/v1/admin/accounts/{acc_id}",
            headers=_auth(admin_tok),
            json={"display_name": "Maria Lead", "bio": "Updated bio"},
        )
        assert patched.status_code == 200
        assert "password_hash" not in patched.text
        assert patched.json()["display_name"] == "Maria Lead"
        assert patched.json()["bio"] == "Updated bio"

        # New DB account can log in
        maria_tok = _login(client, "maria.org", secret_pwd)
        assert client.get("/api/v1/auth/me", headers=_auth(maria_tok)).json()["role"] == "organizer"

        # Unknown account PATCH -> 404 ACCOUNT_NOT_FOUND
        missing = client.patch(
            "/api/v1/admin/accounts/acc_missing",
            headers=_auth(admin_tok),
            json={"display_name": "Nobody"},
        )
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "ACCOUNT_NOT_FOUND"


def test_account_suspension_revokes_sessions_and_blocks_tokens(tmp_path: Path) -> None:
    with _wired_client(tmp_path / "suspend.db") as (client, repo, _store, _sec):
        admin_tok = _login(client, "admin", "admin123")
        created = client.post(
            "/api/v1/admin/accounts",
            headers=_auth(admin_tok),
            json={
                "username": "suspend.me",
                "password": "userpass123",
                "role": "coordinator",
                "display_name": "Suspend Target",
            },
        )
        assert created.status_code == 201
        acc_id = created.json()["id"]

        active_tok = _login(client, "suspend.me", "userpass123")
        assert client.get("/api/v1/auth/me", headers=_auth(active_tok)).status_code == 200

        # Suspend revokes active session rows
        sus = client.patch(
            f"/api/v1/admin/accounts/{acc_id}",
            headers=_auth(admin_tok),
            json={"status": "suspended"},
        )
        assert sus.status_code == 200
        assert sus.json()["status"] == "suspended"

        remaining = repo._conn.execute(
            "SELECT COUNT(*) FROM sessions WHERE account_id = ?",
            (acc_id,),
        ).fetchone()[0]
        assert remaining == 0

        # Existing token AND subsequent login both fail with 403 ACCOUNT_SUSPENDED
        r_old = client.get("/api/v1/auth/me", headers=_auth(active_tok))
        assert r_old.status_code == 403
        assert r_old.json()["error"]["code"] == "ACCOUNT_SUSPENDED"

        r_login = client.post(
            "/api/v1/auth/login",
            json={"username": "suspend.me", "password": "userpass123"},
        )
        assert r_login.status_code == 403
        assert r_login.json()["error"]["code"] == "ACCOUNT_SUSPENDED"

        # Static demo token also blocked when demo account is suspended
        demo_org_row = repo._conn.execute(
            "SELECT id FROM accounts WHERE username = 'organizer'"
        ).fetchone()
        client.patch(
            f"/api/v1/admin/accounts/{demo_org_row['id']}",
            headers=_auth(admin_tok),
            json={"status": "suspended"},
        )
        r_static = client.get("/api/v1/auth/me", headers=_auth("demo-organizer-token"))
        assert r_static.status_code == 403
        assert r_static.json()["error"]["code"] == "ACCOUNT_SUSPENDED"

        # Re-activating allows fresh login while revoked token stays invalid (401)
        react = client.patch(
            f"/api/v1/admin/accounts/{acc_id}",
            headers=_auth(admin_tok),
            json={"status": "active"},
        )
        assert react.status_code == 200
        assert client.get("/api/v1/auth/me", headers=_auth(active_tok)).status_code == 401
        fresh_tok = _login(client, "suspend.me", "userpass123")
        assert client.get("/api/v1/auth/me", headers=_auth(fresh_tok)).status_code == 200


def test_accounts_bulk_csv_import_and_validation(tmp_path: Path) -> None:
    with _wired_client(tmp_path / "csv_import.db") as (client, repo, _store, _sec):
        admin_tok = _login(client, "admin", "admin123")

        # Bad CSVs -> 400 INVALID_CSV without corrupting existing rows
        for filename, content in (
            ("empty.csv", b""),
            ("binary.csv", b"\x00\xff\xfe"),
            ("missing_cols.csv", b"name,email\nAlice,a@example.md\n"),
        ):
            r = client.post(
                "/api/v1/admin/accounts/import",
                headers=_auth(admin_tok),
                files={"file": (filename, content, "text/csv")},
            )
            assert r.status_code == 400, f"{filename}: {r.status_code} {r.text}"
            assert r.json()["error"]["code"] == "INVALID_CSV"

        assert repo._conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 4

        # Valid CSV with: 1 full row, 1 omitted-password row, 1 dup username, 1 invalid role, 1 dup email
        csv_bytes = (
            "username,password,role,display_name,email,phone,experience_tier\n"
            "alice.v,secret123,volunteer,Alice V,alice@example.md,069101010,active\n"
            "bob.v,,volunteer,Bob V,bob@example.md,069202020,mentor\n"
            "alice.v,secret123,volunteer,Alice Dup,alice2@example.md,,newcomer\n"
            "bad.role,secret123,superhero,Bad Role,bad@example.md,,newcomer\n"
            "charlie.v,secret123,volunteer,Charlie Dup,ALICE@example.md,,newcomer\n"
        ).encode("utf-8")
        res = client.post(
            "/api/v1/admin/accounts/import",
            headers=_auth(admin_tok),
            files={"file": ("accounts.csv", csv_bytes, "text/csv")},
        )
        assert res.status_code == 200, res.text
        body = res.json()
        assert body["created"] == 2
        assert body["skipped"] == 3
        assert len(body["conflicts"]) == 3
        assert any("temporary password" in w for w in body["warnings"])
        assert "password_hash" not in res.text

        # Row limit guard (> 5000 rows rejected cleanly)
        too_many_lines = ["username,role"] + [f"u_{i},volunteer" for i in range(5001)]
        over_res = client.post(
            "/api/v1/admin/accounts/import",
            headers=_auth(admin_tok),
            files={"file": ("big.csv", "\n".join(too_many_lines).encode("utf-8"), "text/csv")},
        )
        assert over_res.status_code == 400
        assert over_res.json()["error"]["code"] == "INVALID_CSV"


def test_variant_a_import_auto_linking_and_promote_account(tmp_path: Path) -> None:
    with _wired_client(tmp_path / "variant_a.db") as (client, repo, _store, _sec):
        admin_tok = _login(client, "admin", "admin123")
        org_tok = _login(client, "organizer", "organizer123")

        # Admin creates 1 platform account for known volunteer
        known = client.post(
            "/api/v1/admin/accounts",
            headers=_auth(admin_tok),
            json={
                "username": "known.vol",
                "password": "userpass123",
                "role": "volunteer",
                "display_name": "Known Volunteer",
                "email": "known.vol@example.md",
                "phone": "+37369333444",
            },
        )
        assert known.status_code == 201
        known_acc_id = known.json()["id"]
        accounts_before = repo._conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]

        # Organizer imports volunteers CSV with 1 matching + 1 unknown guest row
        vols_csv = (
            "Nume complet,Email,Telefon,Disponibilitate\n"
            "Known Volunteer,KNOWN.VOL@example.md,+37369333444,sâmbătă\n"
            "Guest Volunteer,guest.vol@example.md,+37369555666,duminică\n"
        ).encode("utf-8")
        imp = client.post(
            "/api/v1/import/volunteers",
            headers=_auth(org_tok),
            files={"file": ("voluntari.csv", vols_csv, "text/csv")},
        )
        assert imp.status_code == 200, imp.text

        # Variant A invariant: ZERO new platform accounts created by organizer import!
        accounts_after = repo._conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
        assert accounts_after == accounts_before

        rows = {
            str(r["full_name"]): dict(r)
            for r in repo._conn.execute(
                "SELECT id, full_name, account_id, account_link_status FROM volunteers"
            ).fetchall()
        }
        assert rows["Known Volunteer"]["account_link_status"] == "linked"
        assert rows["Known Volunteer"]["account_id"] == known_acc_id
        assert rows["Guest Volunteer"]["account_link_status"] == "unlinked"
        assert rows["Guest Volunteer"]["account_id"] is None

        guest_id = rows["Guest Volunteer"]["id"]

        # Unknown event -> 404 EVENT_NOT_FOUND
        bad_evt = client.post(
            f"/api/v1/admin/events/unknown_evt/volunteers/{guest_id}/promote-account",
            headers=_auth(admin_tok),
        )
        assert bad_evt.status_code == 404
        assert bad_evt.json()["error"]["code"] == "EVENT_NOT_FOUND"

        # Promote guest volunteer to full platform account (201)
        prom = client.post(
            f"/api/v1/admin/events/evt_default/volunteers/{guest_id}/promote-account",
            headers=_auth(admin_tok),
        )
        assert prom.status_code == 201, prom.text
        assert "password_hash" not in prom.text
        assert "temp_password" not in prom.text
        pb = prom.json()
        assert pb["account_link_status"] == "linked"
        assert pb["volunteer_id"] == guest_id
        assert pb["event_id"] == "evt_default"
        assert pb["account"]["role"] == "volunteer"

        # DB row updated and accounts count incremented by exactly 1
        updated_guest = repo._conn.execute(
            "SELECT account_id, account_link_status FROM volunteers WHERE id = ?",
            (guest_id,),
        ).fetchone()
        assert updated_guest["account_link_status"] == "linked"
        assert updated_guest["account_id"] == pb["account_id"]
        assert repo._conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == accounts_before + 1

        # Promoting an already-linked volunteer -> 409 ACCOUNT_EXISTS
        dup_prom = client.post(
            f"/api/v1/admin/events/evt_default/volunteers/{guest_id}/promote-account",
            headers=_auth(admin_tok),
        )
        assert dup_prom.status_code == 409
        assert dup_prom.json()["error"]["code"] == "ACCOUNT_EXISTS"


def test_rbac_pii_barrier_for_admin_and_ast_purity(tmp_path: Path) -> None:
    with _wired_client(tmp_path / "rbac.db") as (client, repo, _store, security):
        admin_tok = _login(client, "admin", "admin123")
        org_tok = _login(client, "organizer", "organizer123")
        coord_tok = _login(client, "coordinator", "coordinator123")
        vol_tok = _login(client, "volunteer", "volunteer123")

        admin_endpoints = [
            ("GET", "/api/v1/admin/accounts", {}),
            (
                "POST",
                "/api/v1/admin/accounts",
                {
                    "json": {
                        "username": "nope",
                        "password": "password123",
                        "role": "volunteer",
                        "display_name": "Nope",
                    }
                },
            ),
            (
                "PATCH",
                "/api/v1/admin/accounts/acc_demo_volunteer",
                {"json": {"display_name": "Nope"}},
            ),
            (
                "POST",
                "/api/v1/admin/accounts/import",
                {"files": {"file": ("a.csv", b"username,role\nx,volunteer\n", "text/csv")}},
            ),
            (
                "POST",
                "/api/v1/admin/events/evt_default/volunteers/v_001/promote-account",
                {},
            ),
        ]

        # Unauthenticated -> 401 UNAUTHORIZED
        for method, path, kwargs in admin_endpoints:
            r = client.request(method, path, **kwargs)
            assert r.status_code == 401, f"unauth {method} {path}: {r.status_code}"
            assert r.json()["error"]["code"] == "UNAUTHORIZED"

        # organizer, coordinator, volunteer -> 403 FORBIDDEN on all 5 admin endpoints
        for tok in (org_tok, coord_tok, vol_tok):
            for method, path, kwargs in admin_endpoints:
                r = client.request(method, path, headers=_auth(tok), **kwargs)
                assert r.status_code == 403, f"{method} {path}: {r.status_code}"
                assert r.json()["error"]["code"] == "FORBIDDEN"

        # Admin MUST NOT access /api/v1/volunteers (403 FORBIDDEN)
        adm_vols = client.get("/api/v1/volunteers", headers=_auth(admin_tok))
        assert adm_vols.status_code == 403
        assert adm_vols.json()["error"]["code"] == "FORBIDDEN"

        # serialize_volunteer physically omits pii and is_minor for Role.ADMIN
        vol = repo.get_volunteer("v_002")  # age=16 in fixtures
        assert vol is not None
        adm_ser = security.serialize_volunteer(vol, Role.ADMIN, [], 0.0)
        assert "pii" not in adm_ser
        assert "is_minor" not in adm_ser
        org_ser = security.serialize_volunteer(vol, Role.ORGANIZER, [], 0.0)
        assert "pii" in org_ser
        assert org_ser["is_minor"] is True

    # AST purity checks
    app_dir = Path(__file__).resolve().parent.parent / "app"
    for py_file in (app_dir / "v3_accounts").rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".", 1)[0] not in {"fastapi", "starlette"}
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".", 1)[0] not in {"fastapi", "starlette"}

    router_file = app_dir / "routers" / "v3_accounts.py"
    rtree = ast.parse(router_file.read_text(encoding="utf-8"), filename=str(router_file))
    for node in ast.walk(rtree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("app.repositories")
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert not node.module.startswith("app.repositories")
