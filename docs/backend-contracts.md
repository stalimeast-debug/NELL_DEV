# Backend Inter-Module Contracts (As-Is V3 Complete — Waves 1–3 @ `2da40fe`)

Архитектурный документ описывает **межмодульные контракты бэкенда** (границы слоёв, протоколы, схему SQLite, правила конкурентности и иерархию ошибок).

Связан с [requirements.md](./requirements.md), [ufd.md](./ufd.md) и [api-contract.md](./api-contract.md).

---

## 1. Текущая архитектура — As-Is V3 Complete (Waves 1–3 @ `main` `2da40fe`)

> **Baseline:** На `main @ 2da40fe` (PR #7–#9 Волна 1, PR #10–#12 Волна 2, PR #13–#15 Волна 3) реализованы M0/M1/M2 и **V3 Волны 1–3** (`19` таблиц SQLite, `85` OpenAPI-операций, `113 passed, 1 warning` backend pytest + frontend build `2406` модулей green, `python3 start.py --check` прошёл).

### 1.1. Карта модулей и архитектурные границы

```text
backend/app/
├── main.py                       # FastAPI app, global error handler, EventScopeMiddleware, routers
├── config.py                     # Порты, DEFAULT_LATE_MINUTES, DEMO_ACCOUNTS (incl. admin)
├── dependencies.py               # ЕДИНСТВЕННАЯ точка DI-сборки (SQLiteRepository + сервисы)
├── errors.py                     # Глобальный handler DomainError -> HTTP JSON envelope
├── schemas.py                    # Pydantic v2 HTTP-схемы базового контура
├── domain/                       # СТРОГО pure Python stdlib (0 FastAPI/Pydantic/SQLite)
│   ├── models.py                 # Role: admin | organizer | coordinator | volunteer
│   └── errors.py
├── repositories/
│   ├── port.py                   # StoragePort (15 методов, без изменений сигнатур)
│   ├── event_scope.py            # ContextVar active event_id (DEFAULT_EVENT_ID = "evt_default")
│   ├── in_memory_repo.py         # Эталон для быстрых unit-тестов
│   ├── mock_fixtures.py
│   └── sqlite_repo.py            # Основное постоянное хранилище (WAL + RLock + close + event_id scope)
├── services/                     # Чистые сервисы (0 импортов fastapi/starlette)
│   ├── ports.py                  # 6 Protocol-интерфейсов
│   ├── parser/csv_parser.py      # Парсер ture.csv / voluntari.csv + Disponibilitate
│   ├── import_service.py
│   ├── scheduler.py              # MRV + Swap + ограничения min/max/overlap
│   ├── checkin.py
│   ├── schedule_view.py
│   ├── security.py               # Account lookup + suspension enforcement
│   └── serialization.py
├── m2_organizer/                 # Контур M2 Organizer (подклассы DomainError, event_id scope)
│   ├── errors.py, schemas.py, store.py, service.py, export_stats.py, import_merge.py
├── m2_live/                      # Контур M2 Live (подклассы DomainError, event_id scope)
│   ├── errors.py, schemas.py, store.py, service.py
├── v3_accounts/                  # V3 Волна 1: accounts, PBKDF2, CSV import, promote-account
│   ├── errors.py, schemas.py, store.py, service.py
├── v3_events/                    # V3 Волна 1: events, event_staff, completeness, ASGI middleware
│   ├── errors.py, schemas.py, store.py, service.py, auth_compat.py, middleware.py
├── v3_governance/                # V3 Волна 2: charter, anonymous complaints, dossier, certificate
│   ├── errors.py, schemas.py, store.py, service.py
├── v3_trainings/                 # V3 Волна 2: trainings, completions, 72h/24h reminders, confirmations
│   ├── errors.py, schemas.py, store.py, service.py
├── v3_maps_profiles/             # V3 Волна 3: Google Maps output=embed, event_posts, staff profiles
│   ├── schemas.py, store.py, service.py
├── v3_community/                 # V3 Волна 3: P2P swap_requests, daily 5x5 Zip puzzle_completions
│   ├── errors.py, schemas.py, store.py, service.py
└── routers/                      # Тонкий HTTP-слой (НИКОГДА не импортирует repositories)
    ├── auth.py, imports.py, volunteers.py, shifts.py, checkin.py, schedule.py, dev.py
    ├── m2_organizer.py
    ├── m2_live.py
    ├── v3_accounts.py
    ├── v3_events.py
    ├── v3_governance.py
    ├── v3_trainings.py
    ├── v3_maps_profiles.py
    └── v3_community.py
```

**AST-инварианты (проверяются `backend/tests/test_m02_architecture.py`):**
- `backend/app/domain/` — только стандартная библиотека Python (без `fastapi`, `starlette`, `pydantic`, `sqlite3` и не-доменных импортов `app.*`).
- `backend/app/routers/` — запрещён импорт `app.repositories.*`.
- `backend/app/services/`, `backend/app/repositories/`, а также `store.py`/`service.py` во всех M2/V3 пакетах — запрещены импорты `fastapi`/`starlette`.
- `backend/tests/conftest.py` регистрирует test-only шим `app.store.mock_state` в `sys.modules` для совместимости с `tests/test_m0_contract.py` и изолирует `VOLUNTEER_DB_PATH=":memory:"`. Код приложения никогда не импортирует `app.store`.

### 1.2. Текущая схема SQLite (базовые 8 таблиц M1/M2 + 11 таблиц V3 = 19 таблиц всего, см. раздел 3)

`SQLiteRepository` (`VOLUNTEER_DB_PATH`, по умолчанию `backend/data/event.db`) инициализирует базовые таблицы; `M2OrganizerStore`, `M2LiveStore` и все V3 `*Store` разделяют его `_conn`, `_lock` (`RLock`) и вложенный `_transaction()` (`BEGIN IMMEDIATE` + `SAVEPOINT`):

| Таблица | Владелец | Ключевые колонки |
| --- | --- | --- |
| `shifts` | `SQLiteRepository` | `id PK`, `day`, `day_order`, `start_time`, `end_time`, `duration_hours`, `post_key`, `post_name`, `min_volunteers`, `max_volunteers`, `sort_order`, + M2 аддитивные `archived` (`DEFAULT 0`), `source` (`DEFAULT 'csv'`) |
| `volunteers` | `SQLiteRepository` | `id PK`, `full_name`, `full_name_norm`, `availability_raw`, `availability_status`, `preferred_post`, `merged_count`, `notes_json`, `pii_present`, `pii_email`, `pii_email_norm`, `pii_all_emails_json`, `pii_all_emails_norm`, `pii_phone`, `pii_phone_norm`, `pii_age`, `sort_order`, + M2 аддитивные `archived`, `source`, `availability_source` |
| `availability_slots` | `SQLiteRepository` | `id PK AUTOINCREMENT`, `volunteer_id FK -> volunteers(id) ON DELETE CASCADE`, `day`, `start_time`, `end_time`, `slot_order` |
| `assignments` | `SQLiteRepository` | `PK (shift_id, volunteer_id)` с `ON DELETE CASCADE`, `checkin_status`, `late_minutes`, `worked_hours`, `checked_in_at` |
| `sessions` | `SQLiteRepository` | `token PK`, `user_id`, `display_name`, `role`, `volunteer_id` |
| `import_previews` | `M2OrganizerStore` | `preview_id PK`, `kind`, `db_version`, `payload_json`, `created_at`, `expires_at` |
| `event_log` | `M2LiveStore` | `id PK AUTOINCREMENT`, `event_type`, `shift_id`, `actor_role`, `actor_id`, `subject_volunteer_id`, `related_volunteer_id`, `summary`, `metadata_json`, `created_at` |
| `notifications` | `M2LiveStore` | `id PK AUTOINCREMENT`, `recipient_role`, `recipient_volunteer_id`, `event_log_id FK SET NULL`, `title`, `message`, `is_read`, `created_at` |

**Безопасность транзакций и Windows:**
- Все мутирующие проверки (TOCTOU на `max_volunteers`, `Quick Swap`, `Preview → Apply` по `db_version`) исполняются внутри `_transaction()` под `RLock`.
- `close_repository()` вызывается через `atexit` / в тестах, предотвращая `PermissionError` на Windows.
- `SQLiteRepository` при `seed_fixtures_if_empty=True` заполняет фикстуры только при пустых таблицах `shifts` и `volunteers`.

---

## 2. Межмодульные контракты V3 (Волны 1–3, реализованы на `main @ 2da40fe`)

Новые возможности добавляются по тому же изолированному паттерну, что и `m2_organizer` / `m2_live`: каждый вертикальный пакет содержит `errors.py` (подклассы `DomainError`), `schemas.py`, `store.py` (общий `_conn`/`_lock`/`_transaction()`), `service.py` (без FastAPI), а тонкий роутер живёт в `backend/app/routers/`.

### 2.1. Карта V3 пакетов

| Волна | Пакет / роутер | Ответственность |
| --- | --- | --- |
| **V3 Волна 1** | `v3_accounts` (`routers/v3_accounts.py`) | Таблица `accounts`, эксклюзивное управление аккаунтами и bulk CSV-импорт ролью `admin`, продвижение гостевых записей (`promote-account`), проверка `status != suspended` |
| **V3 Волна 1** | `v3_events` (`routers/v3_events.py`) | Таблица `events` (`evt_default`), `event_staff`, каталог/поиск мероприятий, запись/отмена волонтёра, редактирование карточки и расчёт `missing_fields[]` / `completeness_percent` |
| **V3 Волна 2** | `v3_governance` (`routers/v3_governance.py`) | Устав (`charter_documents`), анонимные жалобы (`complaints`, append-only для `target_role='admin'`), кросс-ивент досье волонтёра и сертификат часов |
| **V3 Волна 2** | `v3_trainings` (`routers/v3_trainings.py`) | Анонимные добровольные обучалки (`trainings`, `training_completions`), валидатор единого JSON/Markdown-формата (для ИИ-генерации), модерация `admin` |
| **V3 Волна 2** | Расширение `m2_live` (или `v3_reminders`) | 72ч confirmation (`unconfirmed/confirmed/declined`), 24ч напоминания, алерты недобора/перебора, фильтрация уведомлений по `event_id` и `category` |
| **V3 Волна 3** | `v3_maps_profiles` (`routers/v3_maps_profiles.py`) | Карты Google Maps `output=embed` (`event_posts`) и публичные профили штаба (`organizer`/`coordinator`) |
| **V3 Волна 3** | `v3_community` (`routers/v3_community.py`) | P2P-биржа замен (`swap_requests`) и ежедневная головоломка Zip (`puzzle_completions`) |

### 2.2. Ключевые межмодульные контракты и фактические точки стыка

1. **`EventContextPort` (`v3_events.service.V3EventsService`):**
   - `resolve_event_id(event_id: Optional[str]) -> str` — возвращает `event_id` или прозрачно `DEFAULT_EVENT_ID = "evt_default"`, проверяя существование (`404 EVENT_NOT_FOUND`).
   - `require_event_access(caller: CallerContext, event_id: str, *, allow_coordinator: bool = False) -> None` — гарантирует доступ `organizer` (и `coordinator`) **только** к ивентам в `event_staff` (`403 EVENT_ACCESS_DENIED`).
   - `require_organizer_pii_scope(caller: CallerContext, event_id: str) -> bool` — возвращает `True` **исключительно** для `role == "organizer"`, закреплённого за `event_id`.
   - Примечание: `EventScopeMiddleware` и `V3GovernanceService` обращаются напрямую к методам хранилищ `V3EventsStore.is_event_staff(...)` и `V3GovernanceStore.is_event_organizer(...)`.

2. **`AccountAuthPort` & Variant A Linking (`v3_accounts`):**
   - **Мутации (`create_account`, `update_account`, `import_accounts_csv`, `promote_volunteer_to_account`)** — строго `Role.ADMIN`.
   - **Автопривязка (`V3AccountsStore.find_unique_account_by_contact` / `link_volunteers_to_accounts_in_tx`):** вызывается через хуки в `dependencies.py` во всех 4 точках создания/обновления волонтёров в границах `get_active_event_id()`:
     - `ImportService` (`POST /api/v1/import/volunteers`) → `reconcile_imported_volunteers()` (`reset_unmatched=True`, строго для активного `event_id`);
     - `ImportMergeService` (`POST /api/v1/import/volunteers/apply`), `M2OrganizerService` (`POST /api/v1/volunteers`, `PATCH /api/v1/volunteers/{id}` при изменении `pii`) и `M2LiveService` (`POST /api/v1/volunteers/apply`) → `reconcile_active_event_volunteers()` (`reset_unmatched=False`, строго для активного `event_id`).
   - **Активность и мульти-ивент резолв волонтёра (`AccountAuthPort` в `services/security.py`):** `V3AccountsStore.authenticate`, `bind_session_account`, `resolve_active_account(user, token)` (проверяет `status != 'suspended'` и резолвит `volunteer_id` строго для активного `event_id` по `account_id`) и `check_revoked_suspended_token(token)` (через `revoked_account_sessions`).

3. **Уведомления (`M2LiveStore`):**
   - `insert_notification(recipient_role, recipient_volunteer_id, event_log_id, title, message, category="shift", shift_id=None, recipient_account_id=None)` — читает `event_id` из `ContextVar`.
   - `list_notifications(..., event_id=None, category=None, actor_account_id=None, all_events=False)` — по умолчанию фильтрует по активному `event_id`; при `all_events=True` возвращает уведомления по всем разрешённым ивентам (`event_staff` для штаба, свои `volunteer_id`/`account_id` для волонтёров).
   - **Инвариант:** никогда не принимает и не записывает `email`, `phone`, `age`, `is_minor` или личность отправителя жалобы.
   - Категории (`category`): `"shift" | "confirmation" | "staffing_alert" | "swap" | "training" | "governance" | "system"`.

4. **Досье (`V3GovernanceService.get_volunteer_dossier`):**
   - Единый метод `get_volunteer_dossier(volunteer_id, caller: CallerContext, *, event_id: Optional[str] = None)` возвращает 2 строго раздельные проекции:
     - `scope: "peer"` (для `volunteer`, `coordinator`, `admin`) — без PII, без заметок организаторов, без оценок-рейтингов (только `experience_tier`, суммарные часы, опциональные бейджи обучалок с `show_badge = 1`).
     - `scope: "organizer"` (только закреплённый за `event_id` `organizer`) — добавляет `organizer_event_context` с историей, заметками и PII **строго в границах `event_id`**.

5. **P2P Swap Board (`v3_community`, Волна 3):**
   - При принятии P2P-заявки (`POST /volunteer/swap-requests/{id}/accept`) внутри **одной** SQLite-транзакции под `RLock` проверяет `status == "open"`, блокирует гонку (`409 SWAP_REQUEST_CLOSED`), делегирует саму замену `M2LiveService.swap_volunteer(..., actor: UserContext)` (переводя `CallerContext` в `UserContext`), дополнительно эмитит уведомление `coordinator` (так как `M2LiveService.swap_volunteer` уведомляет только `organizer`, `out_volunteer_id` и `in_volunteer_id`) и переводит заявку в `accepted`.

6. **Maps & Staff Profiles (`v3_maps_profiles`, Волна 3):**
   - `V3MapsProfilesStore` владеет таблицей `event_posts` и читает исключительно не-PII колонки `accounts` (`id`, `display_name`, `role`, `avatar_url`, `bio`) + `event_staff`.
   - `V3MapsProfilesService` формирует безопасный `embed_url` (`https://maps.google.com/maps?q=...&output=embed`) и возвращает `curated_posts` из `event_posts` в `StaffProfile`.

### 2.3. Межмодульные правила интеграции (уроки V3 Волны 1)

Обязательны для всех контрактов и PR в Волнах 2–3:

1. **ASGI Middleware и `DomainError`:** любой ASGI middleware работает *снаружи* глобального обработчика ошибок FastAPI; он **обязан** перехватывать базовый `app.domain.errors.DomainError` (а не только локальный подкласс пакета) и сериализовать его через `error_response(exc.http_status, exc.code, exc.message, exc.details)`.
2. **Единый владелец общих сериализаторов:** при добавлении аддитивных полей к существующим сущностям (`Volunteer.account_id`/`account_link_status`, `Assignment.confirmation_status`/`confirmed_at`, `Notification.event_id`/`category`/`shift_id`) ровно один backend-контракт явно назначается владельцем правки общего сериализатора, чтобы BE и FE не расходились:
   - `Volunteer.account_id` / `account_link_status` (`GET /api/v1/volunteers`) → **Wave 2 BE-A (`v3_governance`)**;
   - `Assignment.confirmation_status` / `confirmed_at` (`GET /api/v1/shifts`, `GET /api/v1/volunteer/my-schedule`) + `Notification` (`event_id`, `category`, `shift_id`) → **Wave 2 BE-B (`v3_reminders` / `m2_live`)**.
3. **Полный detail-объект в ответах мутаций:** эндпоинты `POST`/`PATCH`/`PUT`, изменяющие ресурс, обязаны возвращать полный канонический объект, зафиксированный в [api-contract.md](./api-contract.md), а не недокументированное частичное подмножество полей.
4. **Без дублирования классов ошибок:** после мержа Волны 1 в `main` переиспользуйте классы из `app.domain.errors`, `app.v3_accounts.errors` и `app.v3_events.errors` напрямую вместо создания локальных дубликатов.
5. **Глобальные маршруты вне `EventScopeMiddleware` и FE `shouldAttachEventId`:** префиксы `/charter`, `/complaints`, `/trainings`, `/staff/`, `/community/`, `/volunteer/me/certificate` (и self-scoped `/volunteers/{id}/dossier`, проверяющий доступ `organizer` внутри самого эндпоинта) должны быть исключены из проверки `event_staff` в `EventScopeMiddleware` и из автоматического добавления `?event_id=` на фронтенде, чтобы `organizer`/`coordinator`, не закреплённые за `evt_default`, не получали ложный `403 EVENT_ACCESS_DENIED`.
6. **Приём `null` для опциональных строковых полей:** все V3 Pydantic request-схемы обязаны принимать `Optional[str] = None` для опциональных текстовых полей (с безопасным приведением `None` к `""` или `NULL` вместо `422 VALIDATION_ERROR`), а `PATCH` с явным `null` обязан очищать поле, а не молча игнорировать его.

---

## 3. Эволюция схемы SQLite в V3 (идемпотентные аддитивные миграции)

Все миграции применяются идемпотентно (`CREATE TABLE IF NOT EXISTS`, `PRAGMA table_info` + `ALTER TABLE ADD COLUMN`).

### 3.1. Стратегия обратной совместимости PK для `shifts` и `volunteers`
- В M1/M2 первичные ключи `shifts(id)` и `volunteers(id)` — строки (`"T01"`, `"v_001"`), на них ссылаются `assignments(shift_id, volunteer_id)` и `availability_slots(volunteer_id)`.
- Чтобы не переписывать M0/M1/M2 SQL-запросы и внешние ключи при переходе на мульти-ивент:
  - Все существующие ID (`T01..T14`, `v_001..`) остаются нетронутыми на **`evt_default`**.
  - Для **новых** (не-дефолтных) мероприятий ID формируются с префиксом события (например, `f"{event_id}:T01"`, `f"{event_id}:v_001"`), либо уникальным сгенерированным ID, с сохранением читаемого `display_code` (`"T01"`) для UI.
  - Запросы во всех старых роутерах получают неявный фильтр `WHERE event_id = ?` (с `event_id = 'evt_default'` при отсутствии query-параметра).

### 3.2. Таблицы и колонки **Волны 1** *(реализовано на `main @ 2da40fe`)*

| Таблица | Операция | Колонки |
| --- | --- | --- |
| `events` | Новая | `id PK`, `slug UNIQUE`, `title`, `description`, `category`, `location_name`, `address`, `lat`, `lng`, `maps_query`, `assembly_point`, `start_date`, `end_date`, `beginner_friendly INTEGER DEFAULT 1`, `status` (`draft \| published \| archived`), `created_by_account_id`, `created_at`, `updated_at` (сидируется `evt_default`) |
| `accounts` | Новая | `id PK`, `username UNIQUE`, `password_hash`, `role` (`admin \| organizer \| coordinator \| volunteer`), `is_super_admin INTEGER DEFAULT 0`, `status` (`active \| suspended`), `display_name`, `email_norm`, `phone_norm`, `avatar_url`, `bio`, `experience_tier` (`newcomer \| active \| mentor`), `created_at`, `updated_at` |
| `event_staff` | Новая | `event_id FK -> events(id) ON DELETE CASCADE`, `account_id FK -> accounts(id) ON DELETE CASCADE`, `staff_role` (`organizer \| coordinator`), `post_key NULL`, `PRIMARY KEY (event_id, account_id, staff_role)` |
| `revoked_account_sessions` | Новая | `token_hash PK`, `account_id NOT NULL`, `revoked_at NOT NULL` *(для возврата `403 ACCOUNT_SUSPENDED` по отозванным токенам заблокированных аккаунтов)* |
| `shifts`, `volunteers`, `assignments`, `import_previews`, `event_log`, `notifications` | `ALTER TABLE` | `event_id TEXT NOT NULL DEFAULT 'evt_default'` (+ индекс по `event_id`) |
| `volunteers` | `ALTER TABLE` | `account_id TEXT NULL REFERENCES accounts(id) ON DELETE SET NULL`, `account_link_status TEXT NOT NULL DEFAULT 'unlinked'` (`linked \| unlinked`) |
| `sessions` | `ALTER TABLE` | `account_id TEXT NULL REFERENCES accounts(id) ON DELETE CASCADE` |
| `notifications` | `ALTER TABLE` | `category TEXT NOT NULL DEFAULT 'shift'`, `recipient_account_id TEXT NULL` |

### 3.3. Таблицы и колонки **Волны 2** *(реализовано на `main @ 2da40fe`)*

| Таблица | Операция | Колонки |
| --- | --- | --- |
| `charter_documents` | Новая | `id PK`, `version INTEGER NOT NULL`, `title`, `content_md`, `updated_by_account_id`, `updated_at` |
| `complaints` | Новая | `id PK AUTOINCREMENT`, `event_id NULL`, `target_role` (`organizer \| coordinator \| admin`), `target_account_id`, `category`, `body`, `reporter_hash` *(только для антиспама, никогда не отдаётся в API)*, `is_append_only INTEGER DEFAULT 0`, `status` (`open \| reviewing \| resolved`), `resolution_note NULL`, `reviewed_by_account_id NULL`, `created_at`, `updated_at` |
| `trainings` | Новая | `id PK`, `title`, `description`, `category`, `duration_minutes`, `content_json` *(единый формат карточек + квиза для ИИ-генерации)*, `status` (`draft \| pending_approval \| published \| rejected`), `author_account_id`, `author_role`, `review_note NULL`, `reviewed_by_account_id NULL`, `created_at`, `updated_at` |
| `training_completions` | Новая | `id PK AUTOINCREMENT`, `training_id FK -> trainings(id) ON DELETE CASCADE`, `completion_hash` *(детерминированный серверный хеш `sha256(f"{server_salt}:{training_id}:{caller_key}")`, никогда не отдаётся в API, `UNIQUE (training_id, completion_hash)` — позволяет вычислять `caller_completed` и идемпотентно переключать `show_badge` даже при `account_id IS NULL`)*, `account_id NULL` *(заполняется только при `show_badge = 1`)*, `show_badge INTEGER DEFAULT 0`, `completed_at` |
| `assignments` | `ALTER TABLE` | `confirmation_status TEXT NOT NULL DEFAULT 'unconfirmed'` (`unconfirmed \| confirmed \| declined`), `confirmed_at NULL`, `reminder_72h_sent_at NULL`, `reminder_24h_sent_at NULL` |
| `notifications` | `ALTER TABLE` | `shift_id TEXT NULL` *(для поля `shift_id` в `GET /api/v1/notifications`)* |

### 3.4. Таблицы и колонки **Волны 3** *(реализовано на `main @ 2da40fe`)*

| Таблица | Операция | Колонки |
| --- | --- | --- |
| `event_posts` | Новая | `event_id FK -> events(id) ON DELETE CASCADE`, `post_key`, `post_name`, `description NULL`, `assembly_point NULL`, `lat NULL`, `lng NULL`, `maps_query NULL`, `coordinator_account_id NULL`, `PRIMARY KEY (event_id, post_key)` |
| `swap_requests` | Новая | `id PK AUTOINCREMENT`, `event_id`, `shift_id`, `out_volunteer_id`, `reason NULL`, `status` (`open \| accepted \| cancelled`), `accepted_by_volunteer_id NULL`, `event_log_id NULL`, `created_at`, `resolved_at NULL` *(+ частичный уникальный индекс `idx_swap_requests_open_unique` по `(event_id, shift_id, out_volunteer_id) WHERE status = 'open'`)* |
| `puzzle_completions` | Новая | `account_id`, `puzzle_date`, `moves_count`, `duration_sec`, `completed_at`, `PRIMARY KEY (account_id, puzzle_date)` |

---

## 4. Единая иерархия ошибок (`DomainError` → HTTP JSON)

Все сервисы и репозитории выбрасывают исключительно подклассы `DomainError` (`app/domain/errors.py`). Глобальный обработчик `app/errors.py` сериализует их в `{ "error": { "code", "message", "details" } }`:

| Контур | HTTP | Код | Назначение |
| --- | --- | --- | --- |
| **M0/M1** | `400` | `INVALID_CSV` | Битый/пустой/неверный CSV |
| **M0/M1** | `401` | `UNAUTHORIZED` / `INVALID_CREDENTIALS` | Нет валидного токена / неверные креды |
| **M0/M1** | `403` | `FORBIDDEN` | Недостаточно прав роли или владения |
| **M0/M1** | `404` | `SHIFT_NOT_FOUND` / `VOLUNTEER_NOT_FOUND` / `ASSIGNMENT_NOT_FOUND` / `NOT_FOUND` | Сущность не найдена |
| **M0/M1** | `409` | `ALREADY_ASSIGNED` / `SHIFT_FULL` / `SHIFT_OVERLAP` | Бизнес-конфликты назначения |
| **M0/M1** | `422` | `NOT_AVAILABLE` / `VALIDATION_ERROR` | Нет слота доступности / невалидные поля |
| **M2 Organizer** | `404` / `410` | `PREVIEW_NOT_FOUND` / `PREVIEW_EXPIRED` | Preview импорта не найден / истёк TTL (30 мин) |
| **M2 Organizer** | `409` | `SHIFT_EXISTS` / `HAS_CHECKINS` / `SHIFT_UPDATE_CONFLICT` / `DUPLICATE_CONTACT` / `ACTIVE_SHIFT_CONFLICT` / `MERGE_OVERLAP_CONFLICT` / `STALE_PREVIEW` | Конфликты CRUD, ручного слияния и `Preview → Apply` |
| **M2 Organizer** | `422` | `CONFIRMATION_REQUIRED` | Сброс ивента без `confirm: true` |
| **M2 Live** | `409` | `CHECKIN_LOCKED` / `ACTIVE_SHIFT_CONFLICT` / `HAS_CHECKINS` / `AMBIGUOUS_CONTACT` | Защита чекинов, активных слотов и неоднозначных контактов walk-in |
| **V3 Волна 1** | `403` | `EVENT_ACCESS_DENIED` / `ACCOUNT_SUSPENDED` | Чужой ивент / заблокированный аккаунт |
| **V3 Волна 1** | `404` | `EVENT_NOT_FOUND` / `ACCOUNT_NOT_FOUND` | Ивент или аккаунт не найден |
| **V3 Волна 1** | `409` | `ACCOUNT_EXISTS` / `ALREADY_ENROLLED` | Дубликат аккаунта / повторная запись на ивент |
| **V3 Волна 2** | `403` | `SELF_MODERATION_FORBIDDEN` | Попытка `admin` прочитать/изменить жалобу на себя |
| **V3 Волна 2** | `404` | `TRAINING_NOT_FOUND` / `COMPLAINT_NOT_FOUND` | Обучалка или жалоба не найдена |
| **V3 Волна 2** | `409` | `CONFIRMATION_LOCKED` | Ответ 72ч после выполненного чекина |
| **V3 Волна 2** | `422` | `INVALID_TRAINING_SCHEMA` | Нарушена JSON/Markdown-схема урока |
| **V3 Волна 3** | `404` | `SWAP_REQUEST_NOT_FOUND` | Заявка P2P-замены не найдена |
| **V3 Волна 3** | `409` | `SWAP_REQUEST_EXISTS` / `SWAP_REQUEST_CLOSED` | Повторная / уже закрытая заявка в бирже замен |

---

## 5. Runtime Mode Separation (`APP_MODE=demo|clean`) и Offline Seed CLI

- **Единый источник истины:** `backend/app/config.py` определяет константы `APP_MODE_DEMO = "demo"`, `APP_MODE_CLEAN = "clean"` и функции `get_app_mode()` / `is_demo_mode()`. Любое значение, отличное от `"clean"` (без учёта регистра и пробелов), безопасно нормализуется к `"demo"`.
- **Поведение по умолчанию (`APP_MODE=demo`):** сохраняет 100% обратную совместимость (`seed_fixtures_if_empty=True`, `seed_demo_accounts=True`, `seed_demo_staff=True`, `allow_demo_accounts=True`).
- **Чистый режим (`APP_MODE=clean` / `python3 start.py --mode clean`):**
  - `SQLiteRepository(..., seed_fixtures_if_empty=False)` не заливает демо-фикстуры.
  - `V3AccountsStore(..., seed_demo_accounts=False)` вместо демо-аккаунтов вызывает `_seed_bootstrap_admin()`: если в таблице `accounts` нет ни одного `role='admin'`, создаёт единственного супер-админа `acc_bootstrap_admin` (`username="admin"`, пароль из `BOOTSTRAP_ADMIN_PASSWORD` либо дефолт `"admin123"`, никогда не логируется).
  - `V3EventsStore(..., seed_demo_staff=False)` создаёт `evt_default` без строк `_DEFAULT_STAFF_SEED`.
  - `SecurityService(..., allow_demo_accounts=False)` отключает `STATIC_TOKENS` и fallback на `ACCOUNTS_BY_USERNAME`.
  - `POST /api/v1/dev/reset` и `GET /api/v1/auth/demo-volunteers` возвращают `403 FORBIDDEN`.
- **Публичный эндпоинт режима:** `backend/app/routers/system.py` (`GET /api/v1/system/mode`) возвращает `{ mode, demo_enabled, db_kind }` (без импортов `app.repositories` и `sqlite3`, без секретов и путей на диске).
- **Детерминированный офлайн seed CLI:** `backend/scripts/seed_demo.py` (`--db`, `--shifts-csv`, `--volunteers-csv`, `--auto-assign`, `--reset`) открывает SQLite через `with SQLiteRepository(..., seed_fixtures_if_empty=False) as repo:` (гарантированное закрытие соединения на Windows), не перезаписывает непустую БД без `--reset` (`status: "skipped_non_empty"`), импортирует CSV или фикстуры через реальные `ImportService` / `SchedulerService` и печатает JSON-сводку без PII.

---

## 6. V4 Hardening, Opt-In Shifts, Event Covers & Email Outbox (`feat/v4-backend-hardening`)

### 6.1. Обновлённые сигнатуры `backend/app/services/ports.py`
- `SecurityServicePort.login(self, username: str, password: str, volunteer_id: Optional[str] = None) -> tuple[str, UserContext]`
- `ScheduleViewServicePort.get_public_schedule(self, *, include_roster: bool = False, event_id: Optional[str] = None, all_events: bool = False) -> dict[str, Any]`
- `SchedulerServicePort.unassign(self, shift_id: str, volunteer_id: str, reason: Optional[str] = None) -> CoverageInfo`

### 6.2. Пакет `backend/app/v4_email/` и таблица `email_outbox`
- `backend/app/v4_email/{__init__,schemas,store,service}.py` (zero `fastapi`/`starlette`, pure Python stdlib `smtplib`, `email.message.EmailMessage`, `threading`).
- `backend/app/routers/v4_email.py` (тонкий admin-only роутер `/api/v1/admin/email-outbox*`, zero `app.repositories`/`sqlite3`).
- Таблица `email_outbox`: `id PK AUTOINCREMENT`, `event_id NULL`, `recipient_email NOT NULL`, `recipient_name NOT NULL DEFAULT ''`, `category NOT NULL`, `subject NOT NULL`, `body NOT NULL`, `status NOT NULL` (`outbox | queued | sent | failed`), `error_message NULL`, `created_at NOT NULL`, `sent_at NULL`.
- Конфигурация в `backend/app/config.py`: `get_email_mode()` (по умолчанию `"outbox"`, без сетевого I/O) и `get_smtp_settings()` (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM`, `SMTP_USE_TLS`).
- 5 точек подключения `EmailService.queue_email(...)`: `SchedulerService.assign`/`auto_assign` (`shift_invitation`), `SchedulerService.unassign` (`shift_removed`), `V3TrainingsService.send_shift_reminders` (`reminder_72h`/`reminder_24h`), `V3GovernanceService.update_admin_complaint` (`complaint_status`, без `reporter_hash`/`reporter_id`), `V3AccountsService.create_account`/`promote_volunteer_to_account` (`account_created`, без plaintext-пароля).

### 6.3. Обложки мероприятий (`events.cover_image_url`) и хранение файлов
- Идемпотентная миграция `ALTER TABLE events ADD COLUMN cover_image_url TEXT NOT NULL DEFAULT ''` в `V3EventsStore._init_schema()`.
- Разрешение директории загрузок (`V3EventsStore.resolve_uploads_dir()`): `<db_dir>/uploads/events/` для файловой SQLite БД (игнорируется через `.gitignore`: `backend/data/uploads/`), либо изолированная временная папка (`tempfile.mkdtemp(prefix="nell_uploads_")`) при `db_path == ":memory:"`.
- Ошибка `InvalidInputError` (`400 INVALID_INPUT`) в `backend/app/v3_events/service.py` (наследник `DomainError`) для пустых/неподдерживаемых/>2MB файлов обложек.

---

## 7. V5 Stretch: Social Media Links (`feat/v5-social-links`, branch-local)

- **Общий валидатор:** `backend/app/v3_maps_profiles/social_links.py` (pure Python stdlib: `json`, `urllib.parse`, `typing`) — константы `ALLOWED_SOCIAL_KEYS` (`website`, `instagram`, `facebook`, `linkedin`, `telegram`), `MAX_SOCIAL_URL_LEN = 300`, функции `validate_social_links(...)` и `parse_social_links_json(...)`.
- **Схема SQLite (аддитивно, без правок `StoragePort`/`SQLiteRepository`):**
  - `events.social_links_json TEXT NOT NULL DEFAULT '{}'` (идемпотентная миграция в `V3EventsStore._init_schema()`).
  - `accounts.social_links_json TEXT NOT NULL DEFAULT '{}'` (идемпотентная миграция в `V3AccountsStore._init_schema()` и защитная проверка в `V3MapsProfilesStore._init_schema()`).
  - Новая таблица `volunteer_social_links(volunteer_id TEXT PRIMARY KEY, social_links_json TEXT NOT NULL DEFAULT '{}', updated_at TEXT NOT NULL)` в `V3GovernanceStore._init_schema()`.
- **Правила доступа:** `GET /api/v1/staff/{account_id}/profile` и `PATCH /api/v1/staff/me/profile` расширены на `role IN ('admin', 'organizer', 'coordinator')` (волонтёры строго исключены); `PUT /api/v1/volunteer/me/social-links` доступен только `volunteer`; `get_volunteer_dossier` добавляет ключ `social_links` только для `self`, `organizer` и `admin`, полностью опуская его для `peer` и `coordinator`.

## 7. V5 Stretch — Volunteer Operational Skills (`feat/v5-volunteer-skills`, branch-isolated)

- **Таблица `volunteer_skills` в `V3GovernanceStore._init_schema()`** (без изменений `StoragePort`, `InMemoryRepository` и `SQLiteRepository`):
  - Колонки: `volunteer_id TEXT NOT NULL`, `skill_key TEXT NOT NULL`, `label TEXT NOT NULL`, `updated_at TEXT NOT NULL`, `PRIMARY KEY (volunteer_id, skill_key)`.
  - Индекс: `idx_volunteer_skills_key ON volunteer_skills(skill_key)`.
  - Методы `V3GovernanceStore`: `replace_volunteer_skills_in_tx(volunteer_id, skills, updated_at)`, `get_volunteer_skills_map(volunteer_ids)`, `get_volunteer_skills(volunteer_id)`.
- **Канонический каталог и нормализация в `backend/app/v3_governance/service.py`:**
  - `SKILLS_CATALOG` — 10 записей (`first_aid`, `translation`, `it_support`, `photography`, `logistics`, `hospitality`, `driving`, `accessibility_support`, `crowd_guidance`, `sound_stage`).
  - `normalize_skill_key(raw)` — `strip`, `lower`, транслитерация румынских букв (`ș/ş→s`, `ț/ţ→t`, `ă/â→a`, `î→i`), `NFKD` + удаление комбинирующих диакритик, замена `[^a-z0-9]+` на `_`, обрезка краевых `_`.
  - Валидация `_validate_and_normalize_skills`: до `10` уникальных навыков, длина `2..40`, без управляющих символов и пустых нормализованных ключей (`422 VALIDATION_ERROR`).
- **Обновлённые сигнатуры `V3GovernanceService`:**
  - `get_skills_catalog(self) -> dict[str, Any]`
  - `update_my_skills(self, payload: VolunteerSkillsUpdateRequest, caller: CallerContext) -> dict[str, Any]`
  - `enrich_volunteers_payload(self, payload: dict[str, Any], *, skill_filter: Optional[str] = None) -> dict[str, Any]`
  - `enrich_volunteer_detail(self, payload: dict[str, Any]) -> dict[str, Any]`
  - `get_volunteer_dossier(...)` — агрегирует `skills` по всем связанным `volunteer_id` во всех скоупах без добавления PII.
- **Схема `backend/app/v3_governance/schemas.py`:** `VolunteerSkillsUpdateRequest(BaseModel)` (`skills: list[str]`).
