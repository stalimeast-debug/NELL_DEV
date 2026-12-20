# User Flow & Use Case Document (UFD) — As-Is V3 Complete (Waves 1–3 @ `main` `2da40fe`)

Документ описывает актуальные пользовательские потоки и сценарии использования (Use Cases) на базе `main @ 2da40fe` (M0/M1/M2, `feat/m2-fe-upgrade`, **V3 Волны 1–3** — PR #7–#15: мульти-ивент, 4 роли с `admin`, устав и жалобы, досье/сертификат, обучалки, 72ч/24ч уведомления, карты Google Maps `output=embed`, профили персонала, P2P-биржа замен и ежедневная мини-игра/гид). Связан с [requirements.md](./requirements.md), [backend-contracts.md](./backend-contracts.md) и [api-contract.md](./api-contract.md).

---

## 1. Легенда статусов

- **`[BE Ready | FE Ready]`** — реализовано и работает end-to-end на `main @ 2da40fe` (`113 passed` pytest, `2406` модулей frontend, `python3 start.py --check` прошёл).

---

## 2. Матрица персон и прав (As-Is V3 @ `main` `2da40fe`)

| Персона | Видимость PII | Контроль аккаунтов (Вариант A) | Возможности M1/M2 (`main @ 2da40fe`) | Возможности V3 Waves 1–3 (`main @ 2da40fe`) |
| --- | --- | --- | --- | --- |
| **Public** (без входа) | **Нет** (ключ `pii` отсутствует; в V4 на `/schedule` также скрыты имена/инициалы и индивидуальные статусы) | Нет | Просмотр `/schedule` *(в V4 анонимно — только счётчики и общие часы)*, экспорт/печать без PII, walk-in заявка | Каталог открытых мероприятий *(в V4 + фильтр `post` и обложки)*, чтение устава, профили штаба (`/staff/:accountId`), просмотр карты |
| **Volunteer** (`volunteer`) | **Нет** (ключ `pii` отсутствует) | Нет | `/my-schedule`, QR-пропуск PNG, Claimable Profile, самозапись/отказ, доступность, отзыв, уведомления | Поиск и запись на мероприятия, подтверждение 72ч/24ч, досье (с защитой новичков) и сертификат, анонимные добровольные обучалки, P2P-биржа замен, жалобы на организаторов/координаторов, Zip-игра и опциональный гид |
| **Coordinator** (`coordinator`) | **Нет** (ключ `pii` отсутствует; поиск без PII) | Нет | Мобильный чекин (`/checkin`, `/checkin/:shiftId`), 3-режимный QR-сканер, `active_count`, Quick Swap без PII, уведомления | Работа строго на назначенных ивентах/постах, карточка/фото для волонтёров, алерты о недоборе/переборе на своём посту, жалобы на организатора |
| **Organizer** (`organizer`, event-scoped) | **Да — только для своих ивентов** (`email`, `all_emails`, `phone`, `age`, `< 18`) | **Нет** (не создаёт аккаунты; сохраняет импорт списка участников своего ивента с автолинком к `accounts` или гостевыми записями) | Импорт CSV (`replace`/`merge` Preview→Resolve), `Action Required`, CRUD смен/волонтёров, ручное слияние, `Auto-Assign` с заморозкой чекинов, статистика, экспорт `timesheet.csv`, сброс ивента, Quick Swap, `event_log` | Управление карточками **своих** ивентов + чеклист `missing_fields`, настройка карты постов, черновики обучалок на премодерацию `admin`, триггеры 72ч/24ч напоминаний, **жалобы на `admin` (append-only)** |
| **Admin** (`admin`, platform governance) | **Нет на `/volunteers`** *(операционный PII остаётся строго за `organizer` ради 8 б. хакатона)* | **Да — эксклюзивно** (создание, роли, блокировка, массовый CSV-импорт `accounts`, продвижение гостевых записей в аккаунты) | *Отсутствует в M2* | Модерация публикации ивентов *(в V4 + обложки)*, создание/управление всеми аккаунтами *(в V4 + ролевая форма и `Email Outbox`)*, редактирование устава, разбор анонимных жалоб (в V4 `Complaints` вынесено в основное меню вместо `Schedule`), публикация/премодерация обучалок, назначение штаба ивентов |

---

## 3. Часть A — Текущие пользовательские потоки (As-Is: M1 + M2 + V3 @ `main` `2da40fe`)

```mermaid
flowchart LR
    CSV["CSV: ture.csv & voluntari.csv"] --> IMP["/import (Organizer)"]
    IMP --> SHIFT["/shifts: Auto-Assign / Manual / Swap (Organizer)"]
    SHIFT --> CHK["/checkin/:shiftId + QR (Coordinator/Organizer)"]
    CHK --> PUB["/schedule + CSV/Print (Public, no PII)"]
    CHK --> MY["/my-schedule + QR Pass (Volunteer)"]
```

### Фактический статус текущих маршрутов (`frontend/src/app/routes.tsx`)

| Маршрут | Роли | Файл | Статус | Что работает |
| --- | --- | --- | --- | --- |
| `/login` | Public | `LoginPage.tsx` | `[BE Ready \| FE Ready]` | Логин/пароль (вкл. `admin`), демо-кнопки, Claimable Profile (`volunteer-login`), динамический список `demo-volunteers`, walk-in заявка, сброс демо-данных. |
| `/import` | `organizer` | `ImportPage.tsx` | `[BE Ready \| FE Ready]` | Загрузка обоих CSV (`ture.csv`, `voluntari.csv`), `merge` Preview→Resolve, `Action Required`, CRUD/слияние смен и волонтёров, `< 18`, статистика, `timesheet.csv`, сброс ивента, автолинк Варианта A. |
| `/shifts` | `organizer` | `ShiftsPage.tsx` | `[BE Ready \| FE Ready]` | Фильтры, `Auto-Assign` с заморозкой чекинов, `active_count`/`is_understaffed_live`, `CandidatePickerModal`, атомарный `QuickSwapModal`, отправка напоминаний 72ч/24ч. |
| `/checkin` | `coordinator`, `organizer` | `CheckinShiftsPage.tsx` | `[BE Ready \| FE Ready]` | Фильтр по дню, прогресс чекина (`checked/total`), `Pending only`, предупреждение `is_understaffed_live`. |
| `/checkin/:shiftId` | `coordinator`, `organizer` | `CheckinDetailPage.tsx` | `[BE Ready \| FE Ready]` | 1-tap `Present`/`Late`/`Absent` (`>= 50px`), 3-режимный `QrCheckinModal`, PII-free Quick Swap, `active_count`, 20s polling. |
| `/schedule` | Public | `PublicSchedulePage.tsx` | `[BE Ready \| FE Ready]` | KPI, фильтры, `active_count`, список имён волонтёров, `Export CSV` (без PII), `Print`, 20s polling. |
| `/my-schedule` | `volunteer` | `MySchedulePage.tsx` | `[BE Ready \| FE Ready]` | Мульти-ивент расписание, открытые смены, самозапись/отказ, подтверждение 72ч, P2P «Ищу замену», редактор доступности, отзыв заявки, QR-пропуск PNG, сертификат, уведомления (`all_events`). |
| `/admin/accounts` | `admin` | `AdminAccountsPage.tsx` | `[BE Ready \| FE Ready]` | CRUD аккаунтов, массовый CSV-импорт `accounts`, продвижение гостевых записей (`promote-account`). |
| `/events`, `/events/:eventId` | Public / Auth | `EventsCatalogPage.tsx`, `EventDetailPage.tsx` | `[BE Ready \| FE Ready]` | Каталог/поиск (`beginner_friendly`), создание/редактирование карточки и `missing_fields`, модерация публикации, назначение штаба, запись/отмена, Google Maps `output=embed` + локации постов (`EventMapSection.tsx`, `PostLocationModal.tsx`) и ссылки на профили штаба. |
| `/staff/:accountId` | Public | `StaffProfilePage.tsx`, `EditMyProfileModal.tsx` | `[BE Ready \| FE Ready]` | Публичный профиль организатора/координатора (`avatar_url`, `bio`, курируемые ивенты и посты) + редактирование своего профиля. |
| `/community` | `volunteer` | `CommunityPage.tsx`, `SwapBoardPanel.tsx`, `DailyRoutePuzzle.tsx`, `OnboardingGuideModal.tsx` | `[BE Ready \| FE Ready]` | P2P-биржа замен, ежедневная головоломка Zip `5x5` и отключаемый онбординг-гид с маскотом (не мешает `/checkin*`). |
| `/charter` | Public | `CharterPage.tsx` | `[BE Ready \| FE Ready]` | Чтение/редактирование устава (`admin`). |
| `/complaints`, `/admin/complaints` | Auth / `admin` | `ComplaintsPage.tsx` | `[BE Ready \| FE Ready]` | Анонимные жалобы (append-only для `admin`, анти-самомодерация) и панель модерации `admin`. |
| `/dossier/:volunteerId`, `/certificate` | Auth / `volunteer` | `DossierPage.tsx`, `CertificatePage.tsx` | `[BE Ready \| FE Ready]` | Кросс-ивент досье (разные виды `peer`/`organizer`) и печатный сертификат часов. |
| `/trainings`, `/trainings/:id` | Public / Auth | `TrainingsCatalogPage.tsx`, `TrainingPlayerPage.tsx` | `[BE Ready \| FE Ready]` | Каталог, плеер карточек/квиза, создание/премодерация (`admin`), добровольное анонимное прохождение (`show_badge`). |

---

## 4. Часть B — Сценарии M1 + M2 (`UC-01`..`UC-17`)

```mermaid
flowchart TD
    ORG["Organizer"] -->|"Import / CRUD / Export"| SYS["Volunteer Event Coordinator + SQLite"]
    ORG -->|"Auto-Assign / Manual / Quick Swap"| SYS
    COORD["Coordinator (Phone)"] -->|"Check-in / QR / Quick Swap"| SYS
    VOL["Volunteer"] -->|"Sign up / Drop / Availability / QR Badge"| SYS
    VOLNEW["New Walk-in Volunteer"] -->|"Apply / Withdraw"| SYS
    SYS -->|"In-App Alerts (no external API)"| ORG
    SYS -->|"In-App Alerts (no external API)"| VOL
    SYS -->|"Live Schedule & Hours (no PII)"| PUB["Public"]
```

- **`UC-01` — Вход и переключение роли (`Claimable Profile`)** `[BE Ready | FE Ready]` — логин/пароль или демо-вход; в M2 волонтёр может войти по email/phone с единым ответом `401 INVALID_CREDENTIALS`. Обратное: `Logout`.
- **`UC-02` — Импорт смен и волонтёров с отчётом дублей** `[BE Ready | FE Ready]` — загрузка `ture.csv` и `voluntari.csv`, слияние дублей (`150 → 120`), классификация `Disponibilitate`, `warnings`. Ошибки: `400 INVALID_CSV` без повреждения SQLite.
- **`UC-03` — Автораспределение смен** `[BE Ready | FE Ready]` — MRV `Auto-Assign` (`reset_existing: false | true`, заморозка чекинов), флаг `uncovered`.
- **`UC-04` — Ручное назначение и снятие волонтёра** `[BE Ready | FE Ready]` — подбор из `CandidatePickerModal`, проверки `409 SHIFT_FULL / SHIFT_OVERLAP / ALREADY_ASSIGNED`, `422 NOT_AVAILABLE`.
- **`UC-05` — Мобильный чекин и расчёт часов** `[BE Ready | FE Ready]` — 1-tap `Present / Late / Absent`, кастомные `late_minutes`, сброс в `pending`, мгновенный пересчёт часов, 20s polling.
- **`UC-06` — Публичное расписание без PII** `[BE Ready | FE Ready]` — `/schedule` со списком имён, покрытием, часами, `Export CSV` и `Print`.
- **`UC-07` — Личное расписание волонтёра** `[BE Ready | FE Ready]` — `/my-schedule` с часами, статусами и QR-пропуском.
- **`UC-08` — Ручной CRUD смен/волонтёров и ручное слияние** `[BE Ready | FE Ready]` — создание/правка/архивирование (`archived` при наличии чекинов), `< 18` только для `organizer`, `409 SHIFT_UPDATE_CONFLICT`.
- **`UC-09` — Статистика, экспорт табеля и сброс ивента** `[BE Ready | FE Ready]` — `stats/overview`, `timesheet.csv` (`organizer`), `schedule.csv` (без PII), `event/reset` (`confirm: true`).
- **`UC-10` — Быстрая замена в 1 клик (Quick Swap)** `[BE Ready | FE Ready]` — атомарная замена под `RLock` через PII-free `swap-candidates` + запись в `event_log`.
- **`UC-11` — Самозапись на открытую смену и отказ** `[BE Ready | FE Ready]` — TOCTOU-safe запись; отказ запрещён после чекина (`409 CHECKIN_LOCKED`).
- **`UC-12` — Обновление доступности и walk-in заявка** `[BE Ready | FE Ready]` — запрет удаления слота активной смены (`409 ACTIVE_SHIFT_CONFLICT`); walk-in привязывается к существующему профилю при совпадении контакта (`claimed_existing`).
- **`UC-13` — Офлайн QR Check-in** `[FE Ready]` — QR содержит строго `volcheck:v1:<id>`; 3 режима (камера / фото HTTP-фолбэк / ручной ввод).
- **`UC-14` — Офлайн In-App уведомления и `event_log`** `[BE Ready | FE Ready]` — уведомления по ролям и журнал событий без PII.
- **`UC-15` — Доимпорт CSV `merge` (`Preview → Resolve → Apply`)** `[BE Ready | FE Ready]` — `skip / overwrite / merge_fields / create_new`, разделение ложных склеек, проверка `db_version` (`409 STALE_PREVIEW`).
- **`UC-16` — Очередь «Требуют внимания» (`Action Required`)** `[BE Ready | FE Ready]` — перевод `unknown/empty/out_of_event` в `valid` в 2 клика.
- **`UC-17` — Живое покрытие (`active_count`) при `absent`** `[BE Ready | FE Ready]` — `active_count = assigned - absent`, `is_understaffed_live`, заморозка чекинов при `reset_existing=true`.

### Защитные сценарии при конфликтах (сохраняются и в V3)
- `PATCH /shifts/{id}` → `409 SHIFT_UPDATE_CONFLICT` (список затронутых + опция снять и уведомить).
- `POST /import/*/apply` → `409 STALE_PREVIEW` / `410 PREVIEW_EXPIRED` (обновление превью под `RLock`).
- `PUT /volunteer/me/availability` → `409 ACTIVE_SHIFT_CONFLICT` (указание блокирующей смены).
- Гонки за последнее место / замену → `409 SHIFT_FULL` / `404` + автоперечитка смены.

---

## 5. Часть B2 — Целевые сценарии V3 Platform (`UC-18`..`UC-28`)

```mermaid
flowchart TD
    ADM["Admin (Governance)"] -->|"Accounts / Bulk Import / Promote"| PLAT["Multi-Event Platform (SQLite + evt_default)"]
    ADM -->|"Approve Events / Moderate Trainings / Charter"| PLAT
    ADM -->|"Review Complaints (non-target only)"| PLAT
    ORG["Organizer (Event-Scoped)"] -->|"Edit Event + Completeness / Import Roster / Reminders"| PLAT
    ORG -->|"Appeal vs Admin (append-only)"| PLAT
    COORD["Coordinator"] -->|"Check-in / Staff Profile / Alerts"| PLAT
    VOL["Volunteer"] -->|"Search & Enroll Events / 72h Confirm / Dossier"| PLAT
    VOL -->|"Trainings / P2P Swap Board / Daily Zip Puzzle"| PLAT
    PLAT -->|"Google Maps iframe + Offline Address"| PUB["Public / Volunteers"]
```

### Волна 1 — Фундаментальные миграции (Мульти-ивент + `admin` + Аккаунты) — `[BE Ready | FE Ready]`

#### `UC-18` — Управление аккаунтами платформы и массовый импорт (`Admin`, Вариант A)
- **Актор:** `Admin` (`[BE Ready | FE Ready]`, `REQ-V3-02`).
- **Основной поток:** Открывает панель `Admin → Accounts` → создаёт аккаунт вручную, меняет роль (`organizer`/`coordinator`/`volunteer`/`admin`), загружает CSV для массового создания аккаунтов (`POST /api/v1/admin/accounts/import`), либо просматривает непривязанные гостевые записи из ростера ивента (`account_link_status = "unlinked"`) и в 1 клик повышает их до платформенного аккаунта (`promote-account`).
- **Обратное действие:** Перевод аккаунта в `suspended` (с отзывом сессий) и последующая разблокировка без потери истории смен.
- **Ошибки и инварианты:** Попытка `organizer` вызвать `/api/v1/admin/accounts*` → `403 FORBIDDEN`. Дубликат username/email при создании → `409 ACCOUNT_EXISTS`. Импорт `voluntari.csv`, `Preview → Apply`, ручное создание и walk-in заявка автоматически связывают строки с существующими `accounts` (`account_link_status="linked"`) либо создают гостевую запись `unlinked` строго внутри активного ивента.

#### `UC-19` — Создание/редактирование мероприятия и чеклист незаполненных полей
- **Актор:** `Organizer` (свои ивенты) / `Admin` (публикация и штаб) (`[BE Ready | FE Ready]`, `REQ-V3-04`).
- **Основной поток:** Организатор создаёт черновик ивента или редактирует карточку (`title`, описание, категория, `beginner_friendly`, даты/дни, адрес, координаты, точка сбора) → сервер возвращает `completeness_percent` и `missing_fields[]` → UI подсвечивает незаполненные пункты (например: *«Нет точки сбора на карте», «Не назначен координатор поста Info-point», «2 смены без описания»*) → `admin` назначает команду штаба (`PUT /events/{id}/staff`) и одобряет публикацию (`POST /admin/events/{id}/approve`).
- **Обратное действие:** Снятие с публикации / перевод в `archived` (`DELETE /events/{id}` при наличии чекинов архивирует, не удаляя историю).
- **Ошибки:** Попытка редактировать чужой ивент → `403 EVENT_ACCESS_DENIED`.

#### `UC-20` — Поиск и запись волонтёра на мероприятия
- **Актор:** `Volunteer` / `Public` (просмотр) (`[BE Ready | FE Ready]`, `REQ-V3-03`).
- **Основной поток:** Открывает каталог `/events` → ищет по названию, городу, дням/датам, категории или фильтру **`Для новичков (beginner_friendly)`** → открывает карточку ивента (видит описание, посты, карту, координаторов) → нажимает «Участвовать» (`POST /events/{id}/enroll`) → попадает в ростер ивента и переходит к выбору смен.
- **Обратное действие:** Отмена участия (`DELETE /events/{id}/enroll`) — запрещена при наличии чекинов (`409 HAS_CHECKINS`).
- **Ошибки:** Повторная запись → `409 ALREADY_ENROLLED`.

### Волна 2 — Доверие, устав, досье, обучалки и 72ч/24ч уведомления — `[BE Ready | FE Ready]`

#### `UC-21` — Устав и анонимные жалобы (вкл. жалобы организаторов на `admin`)
- **Актор:** `Volunteer` / `Coordinator` / `Organizer` → разбор `Admin` (`[BE Ready | FE Ready]`, `REQ-V3-05`).
- **Основной поток:**
  1. Любой пользователь читает актуальный Устав (`GET /api/v1/charter`, редактируется только `admin`).
  2. Волонтёр/персонал отправляет анонимную жалобу на `organizer` или `coordinator` (`POST /api/v1/complaints`) → попадает в очередь `admin` без имени/email отправителя.
  3. **`Organizer` подаёт анонимную жалобу на конкретного `admin`** → запись сохраняется в **append-only** режиме, **скрыта от целевого `admin`** и видна только другим `admin` / `super_admin`.
- **Обратное действие:** Изменение статуса рассмотрения (`open → reviewing → resolved`). Физическое удаление жалобы на `admin` запрещено.
- **Ошибки:** Попытка `volunteer`/`coordinator` пожаловаться на `admin` → `403 FORBIDDEN`; попытка целевого `admin` открыть жалобу на себя → `403 SELF_MODERATION_FORBIDDEN`.

#### `UC-22` — Кросс-ивент досье волонтёра с защитой новичков и сертификатом
- **Актор:** `Volunteer` / `Organizer` (`[BE Ready | FE Ready]`, `REQ-V3-06`).
- **Основной поток:** Открывает профиль волонтёра (`GET /volunteers/{id}/dossier`):
  - **Другой волонтёр** видит имя, аватар, нейтральный уровень (`newcomer / active / mentor`), суммарные часы и добровольно открытые бейджи обучалок (0 PII, 0 заметок, 0 оценок-звёзд).
  - **Организатор** (только для участника *своего* ивента) видит то же + историю и заметки **строго по своим мероприятиям**; при планировании смен система мягко подсказывает добавить новичка в пару к наставнику.
  - Волонтёр в 1 клик открывает/печатает **Сертификат подтверждённых часов** (`GET /volunteer/me/certificate`).
- **Обратное действие:** Скрытие/показ опциональных бейджей обучалок в профиле.
- **Ошибки:** Организатор запрашивает чужого волонтёра (не из своего ивента) → `403 EVENT_ACCESS_DENIED`.

#### `UC-23` — Анонимные добровольные обучалки и модерация
- **Актор:** `Admin` (публикация/модерация), `Organizer` (создание черновиков), `Volunteer` (прохождение) (`[BE Ready | FE Ready]`, `REQ-V3-07`).
- **Основной поток:**
  1. `Admin` публикует урок сразу или `Organizer` загружает структурированный JSON/Markdown-урок (созданный вручную или по единому шаблону/скиллу для ИИ) → статус `pending_approval` → `Admin` одобряет (`published`) или отклоняет с комментарием (`rejected`).
  2. Волонтёр добровольно и анонимно проходит карточки и мини-квиз → по желанию включает бейдж `show_badge: true` в своём досье.
- **Обратное действие:** Отзыв публикации / возврат в `draft`; отключение `show_badge: false`.
- **Ошибки:** Невалидная структура урока → `422 INVALID_TRAINING_SCHEMA`.

#### `UC-24` — Вкладка уведомлений, 72ч Confirmation, 24ч напоминания и алерты штаба
- **Актор:** `Organizer`, `Coordinator`, `Volunteer` (`[BE Ready | FE Ready]`, `REQ-V3-08`).
- **Основной поток:**
  1. Организатор запускает напоминание для смены/ивента (`POST /shifts/{id}/reminders` с типом `confirmation_72h` или `reminder_24h`), либо копирует готовый дайджест для внешней почты (`mailto:`).
  2. Волонтёр видит релевантное уведомление во вкладке `Notifications` (с переключателем активный ивент / `all_events=true`) и двумя крупными кнопками: **«Подтверждаю» (`confirmed`) / «Не смогу» (`declined`)** (`POST /volunteer/shifts/{id}/confirm`).
  3. При `declined` или падении `active_count < min_volunteers` (или достижении `max_volunteers`) курирующие `organizer` и `coordinator` **этого** ивента получают таргетированный алерт.
- **Обратное действие:** Изменение ответа до начала чекина (`confirmed ↔ declined`); после чекина — `409 CONFIRMATION_LOCKED`.

### Волна 3 — Карты, профили персонала, P2P-замены и комьюнити — `[BE Ready | FE Ready]`

#### `UC-25` — Карта мероприятия и постов (`Google Maps iframe` + офлайн-fallback)
- **Актор:** `Public` / `Volunteer` / `Coordinator` / `Organizer` (`[BE Ready | FE Ready]`, `REQ-V3-09`).
- **Основной поток:** Организатор задаёт координаты или поисковый запрос карты и точку сбора (`PUT /events/{id}/posts/{post_key}/location`). На странице мероприятия и в смене волонтёра отображается бесплатный Google Maps `output=embed` `iframe` + текстовый адрес, точка сбора и кнопка **«Открыть в Google Maps»**.
- **Обратное действие:** Сброс/правка координат; при отсутствии сети пользователь всегда видит текстовый адрес и описание ориентира.

#### `UC-26` — Публичные профили и фото организаторов/координаторов
- **Актор:** `Volunteer` / `Public` (просмотр), `Organizer` / `Coordinator` (правка своего профиля) (`[BE Ready | FE Ready]`, `REQ-V3-10`).
- **Основной поток:** Персонал загружает фото/аватар и короткое описание (`PATCH /staff/me/profile`). В карточке мероприятия и смены волонтёр видит: *«Ваш координатор: Анна (фото) · Пост Info-point · Курирует: 2 мероприятия»*.
- **Обратное действие:** Обновление/удаление фото и био. PII волонтёров отсутствует.

#### `UC-27` — Peer-to-Peer «Биржа замен» (Swap Board)
- **Актор:** `Volunteer` (`[BE Ready | FE Ready]`, `REQ-V3-11`).
- **Основной поток:** Волонтёр A нажимает **«Ищу замену»** (`POST /volunteer/shifts/{shift_id}/swap-request`) → слот остаётся за A до момента перехвата, но появляется в общем списке замен (`GET /volunteer/swap-requests`) у подходящих волонтёров → волонтёр B нажимает **«Подхватить смену»** (`POST /volunteer/swap-requests/{req_id}/accept`) → атомарная замена под `RLock` через логику M2 `Quick Swap`, запись в `event_log`, уведомления A, B, координатору и организатору.
- **Обратное действие:** A может отозвать заявку (`DELETE /volunteer/swap-requests/{req_id}`), пока её не приняли.
- **Ошибки:** Гонка двух кандидатов B1 и B2 → второй получает `409 SWAP_REQUEST_CLOSED`.

#### `UC-28` — Ежедневная мини-игра (LinkedIn Zip-стиль) и опциональный гид/маскот
- **Актор:** `Volunteer` (`[BE Ready | FE Ready]`, `REQ-V3-12`).
- **Основной поток:** Между ивентами волонтёр заходит в изолированную вкладку **Community** (`/community`) и проходит ежедневную головоломку «Соедини все посты маршрутом» (`GET /community/daily-puzzle` → `complete`). При первом входе новичка может показаться лёгкий 3-шаговый тур от маскота-пчелы.
- **Обратное действие:** Кнопка «Пропустить / больше не показывать» для тура (доступен повторно через `?` в шапке); сброс текущей сетки головоломки. Чекин координатора никогда не перекрывается.

---

## 6. Часть C — Сценарий 5-минутного живого демо (под слайд 4 жюри)

| Время | Шаг | Что показать | База / Усиление |
| --- | --- | --- | --- |
| `0:00–0:45` | Проблема и запуск | `python3 start.py` (одна команда), открытие на телефоне/экране по LAN URL, роль `organizer` | **M1 (готово)** |
| `0:45–1:45` | Импорт грязных CSV | Загрузка `ture.csv` и `voluntari.csv`: `150 → 120` уникальных волонтёров, слитые дубли, парсинг `Disponibilitate`, показ `warnings` | **M1 (готово)** |
| `1:45–2:30` | Распределение | `Auto-Assign` (< 0.1s), фильтр `only_uncovered`, ручное доназначение из кандидатов, атомарный Quick Swap в 1 клик | **M1 + M2 (готово)** |
| `2:30–3:30` | Мобильный чекин и PII | Переключение на `coordinator` на телефоне: **отсутствие PII** (в UI и DevTools/curl), чекин `Late 15m` → пересчёт часов, QR-сканер | **M1 + M2 (готово)** |
| `3:30–4:20` | Публичное расписание и волонтёр | Без авторизации `/schedule`: список имён, покрытие, часы, Export CSV/Print; затем `/my-schedule` с QR-пропуском, самозаписью и P2P-заменой | **M1 + M2 + V3 (готово)** |
| `4:20–5:00` | Надёжность и возможности V3 | Перезапуск сервера (данные из SQLite на месте); краткий обзор V3 (`admin`, мульти-ивент, 72ч, карты, обучалки, `/community`) и переход к Q&A | **M1 + V3 (готово)** |

### 6.1. План автоматического Playwright-демо и регрессии *(следующий шаг проверки)*

1. **Базовый регрессионный сценарий (на `main @ 2da40fe`):**
   - Запуск против чистого `VOLUNTEER_DB_PATH` → вход `organizer` → импорт `ture.csv` + `voluntari.csv` (`14` смен, `120` уникальных) → `Auto-Assign` → проверка `0` console errors и `0` горизонтального скролла на `360px` и `1280px` → вход `coordinator` → проверка отсутствия `"pii"`/`@gmail.com`/`+373` в сетевых ответах → чекин `Present`/`Late 15m`/`Absent` + QR-код → проверка `/schedule` и `Export CSV` → перезапуск бэкенда и проверка сохранности SQLite.
2. **Расширенный V3 showcase-сценарий (`main @ 2da40fe`):**
   - `Admin` импортирует аккаунты CSV → создаёт/одобряет 2-й ивент → `Volunteer` находит `beginner_friendly` ивент, проходит обучалку, подтверждает 72ч смену, открывает карту, `/staff/:accountId`, `/community` (P2P-биржу замен и ежедневную Zip-игру) → `Organizer` отправляет жалобу на `admin` и проверяет, что целевой `admin` её не видит.

---

## 7. Часть B3 — Целевые сценарии V4 (`UC-29`..`UC-32`, контракты 16 и 17)

#### `UC-29` — Приватное публичное расписание и кросс-ивент поиск по постам (`V4-R1`, `V4-R3`)
- **Актор:** `Public` / `Auth` (`[Planned: Contracts 16 & 17]`).
- **Основной поток:**
  1. Анонимный гость открывает `/schedule`: видит смены, посты, время, покрытие (`assigned_count / max_volunteers`) и общие метрики **`Event Planned Hours`** / **`Event Worked Hours`**, но **без имён, инициалов и индивидуальных статусов чекина** (`roster_redacted: true`, `assignments: []`).
  2. Авторизованный пользователь на `/schedule` видит имена сокомандников (0 PII), может выбрать конкретное мероприятие или `All events` и переключить группировку **`By Event` / `By Day`**.
  3. На `/events` пользователь ищет мероприятия по нужному посту (`post`), чтобы сразу увидеть, где требуется конкретная роль.
- **Ошибки и инварианты:** Запрос `/api/v1/volunteers/{id}/dossier` без токена возвращает `401 UNAUTHORIZED`.

#### `UC-30` — Opt-in приглашения (`invited`) и защита при снятии со смены (`V4-R4`, `V4-R7`)
- **Актор:** `Organizer` / `Volunteer` / `Admin` (`[Planned: Contracts 16 & 17]`).
- **Основной поток:**
  1. Организатор назначает волонтёра вручную или запускает `Auto-Assign` → создаётся статус **`invited`**, уходят уведомление и email.
  2. Волонтёр на `/my-schedule` нажимает **`Accept Shift`** (`confirmed`) либо **`Decline`** (с опциональной причиной и `release_slot: true`, немедленно освобождающим место). Самозапись волонтёра сразу ставит `confirmed`.
  3. При снятии волонтёра организатор указывает обязательную причину (`reason`, `>= 5` символов в UI) → запись попадает в `event_log`, волонтёр получает уведомление + email с кнопками **`Find replacement shift`** (`/my-schedule#open-shifts`) и **`Contest removal`** (предзаполненный `/complaints`).
- **Ошибки и инварианты:** Снятие после чекина (`present`/`late`) запрещено (`409 CHECKIN_LOCKED`). Подтверждение/отказ/сброс для уже отмеченной или прошедшей смены скрыты в UI и блокируются сервером (`409`).

#### `UC-31` — Почтовый Outbox и опциональная SMTP-доставка (`V4-R8`)
- **Актор:** `Admin` (`[Planned: Contracts 16 & 17]`).
- **Основной поток:** При каждом критичном событии (приглашение, снятие с причиной, 72ч/24ч напоминание, ответ по жалобе, создание/продвижение аккаунта) `EmailService` сохраняет письмо в `email_outbox` (`EMAIL_MODE=outbox`, работает оффлайн без ключей) либо дополнительно отправляет через фоновый `smtplib` (`EMAIL_MODE=smtp`). Админ на вкладке **`Email Outbox`** в `/admin/accounts` фильтрует письма по статусу/категории, читает текст и при необходимости нажимает **`Resend`**.
- **Ошибки:** Не-админ получает `403 FORBIDDEN`. Ошибки SMTP пишутся в `status="failed"` + `error_message` и никогда не ломают основной HTTP-запрос.

#### `UC-32` — Необязательные обложки мероприятий (`V4-R9`)
- **Актор:** `Admin` / курирующий `Organizer` (`[Planned: Contracts 16 & 17]`).
- **Основной поток:** В `EventEditorModal` пользователь может выбрать один из 4 оффлайн-пресетов (`Festival`, `Community`, `Outdoors`, `Conference`), загрузить файл (`JPG/PNG/WebP <= 2 MB`), вставить `https://` URL или удалить обложку. На `/events` и `/events/:eventId` обложка рендерится в `aspect-[16/9]` и тихо скрывается при `onError`; если обложка не задана, карточка остаётся чистой типографической.
- **Ошибки и инварианты:** `javascript:`, `data:`, `http://`, пути с `..`, файлы `> 2 MB` или с неверными magic bytes отклоняются (`400`/`422`). Незаданная обложка не попадает в `missing_fields`.

#### `UC-33` — Навыки волонтёров и фильтр организатора по навыку (`FR-V5-SKILLS-01`, `FR-V5-SKILLS-02`, `NFR-V5-SKILLS-01`)
- **Актор:** `Volunteer` / `Organizer` / `Coordinator` (`[Stretch: feat/v5-volunteer-skills]`).
- **Основной поток:**
  1. Волонтёр на `/my-schedule` в карточке **`My Skills`** выбирает теги из каталога (`GET /api/v1/skills/catalog`) и/или добавляет свой тег (`2..40` символов, счётчик `X / 10`), затем нажимает **`Save Skills`** (`PUT /api/v1/volunteer/me/skills`). Навыки нормализуются (включая румынские диакритики), дедуплицируются и сохраняются в SQLite-таблице `volunteer_skills`.
  2. Организатор или координатор в каталоге волонтёров (`VolunteersDirectory`) выбирает навык из выпадающего списка или вводит пользовательский тег (`Custom skill...`), что вызывает `GET /api/v1/volunteers?skill=...` и отображает до 4 бейджей навыков (`+N` для остальных) без оценок и звёзд.
  3. В досье волонтёра (`/dossier/:volunteerId`) навыки отображаются нейтральными бейджами `Declared Skills` во всех разрешённых скоупах (`self`, `peer`, `organizer`, `admin`).
- **Ошибки и крайние ветки:**
  - Неавторизованный `PUT /api/v1/volunteer/me/skills` → `401 UNAUTHORIZED`; `organizer`/`coordinator`/`admin` → `403 FORBIDDEN`.
  - Профиль волонтёра отсутствует в активном мероприятии → `404 NOT_FOUND`.
  - Более `10` уникальных навыков, пустая строка, длина `< 2` или `> 40`, управляющие символы или строка только из пунктуации → `422 VALIDATION_ERROR`.
  - Фильтр `?skill=%` или `?skill=_` (или несуществующий навык) → `total: 0, items: []` без wildcard-обхода.
  - Ответ `coordinator` на `GET /api/v1/volunteers?skill=...` физически не содержит ключ `pii` (`email`/`phone`/`age`).

### `UC-34` — Социальные ссылки мероприятий, штаба, админов и волонтёров (`feat/v5-social-links`, branch-local)
- **Публичные ссылки мероприятий:** `admin` и назначенный `organizer` редактируют опциональные `website`/`instagram`/`facebook`/`linkedin`/`telegram` (`https://` only) в `EventEditorModal`. Отображаются на `/events/:id` через `SocialLinksRow` (`rel="noopener noreferrer"`), а в каталоге `/events` показывается компактный бейдж количества ссылок.
- **Публичные ссылки штаба и админов:** `admin`, `organizer` и `coordinator` редактируют свои ссылки через `EditMyProfileModal` (`PATCH /api/v1/staff/me/profile`); также доступно админу в `AccountCrudModal` для любой роли. Публично читаются на `/staff/:accountId` (аккаунты волонтёров остаются `404 ACCOUNT_NOT_FOUND`).
- **Приватные ссылки волонтёров:** волонтёр управляет своими ссылками в блоке `My Social Links` на `/my-schedule` (`PUT /api/v1/volunteer/me/social-links`). Ссылки видны только самому волонтёру, назначенному `organizer` и `admin` в досье; полностью скрыты из `/schedule`, координаторских экранов, `/staff/:accountId` и peer-досье.
