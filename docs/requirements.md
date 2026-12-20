# Requirements — Volunteer Event Coordinator (As-Is V3 Complete — Waves 1–3 @ `main` `2da40fe`)

Документ фиксирует актуальные требования и фактический статус реализации на базе `main @ 2da40fe` (M0/M1/M2, `feat/m2-fe-upgrade`, **V3 Волны 1–3** — PR #7–#15, `19` таблиц SQLite, `85` OpenAPI-операций, `113 passed` тестов бэкенда, `2406` модулей фронтенда, `python3 start.py --check` прошёл).

---

## 1. Назначение и принцип итеративного развития

- **Текущая база (As-Is @ `main` `2da40fe`):**
  - **M1 + M2 (BE + FE) и V3 Волны 1–3 (BE + FE)** полностью интегрированы в `main`: парсер CSV + `Disponibilitate`, MRV-распределитель, `SQLiteRepository` (`backend/data/event.db`), мульти-ивент (`evt_default`), 4 роли с `admin` (**Вариант A**), устав и анонимные жалобы, кросс-ивент досье и сертификат, добровольные анонимные обучалки, 72ч/24ч уведомления (включая `all_events=true`), карты Google Maps `output=embed` + офлайн-fallback (`v3_maps_profiles`), публичные профили персонала, P2P-биржа замен поверх Quick Swap и ежедневная головоломка Zip + отключаемый онбординг-гид (`v3_community`).
  - **M2 Frontend Upgrade** и **V3 FE Waves 1–3** подключены к бэкенду без правки дизайн-слоя `index.css` и визуальных примитивов `shared/ui/*`.
- **Главное правило совместимости:** все изменения `/api/v1` выполнены **строго аддитивно** — существующие M0/M1/M2 маршруты (см. [api-contract.md](./api-contract.md)) работают на прозрачном ивенте по умолчанию (`evt_default`) без ломки чеклиста менторов.

---

## 2. Привязка к критериям оценки хакатона (100 баллов)

### Technical Part — 50 баллов (проверяется менторами по фиксированному чеклисту)

| Категория | Баллы | Детализация | Текущий статус (As-Is) |
| --- | --- | --- | --- |
| Import and duplicates | **10** | CSV read without errors (**2**) · duplicates merged correctly (**4**) · availability turned into the right hours (**4**) | **BE Done + FE Done** (включая двухшаговый `merge` Preview→Resolve) |
| Shift assignment | **10** | respects availability (**4**) · respects each shift's min and max (**3**) · flags uncovered shifts (**3**) | **BE Done + FE Done** (включая живое `active_count` и заморозку чекинов) |
| Check-in and hours worked | **8** | present / late / absent check-in from a phone (**4**) · hours worked calculated correctly (**4**) | **BE Done + FE Done** (включая 20s polling и атомарный Quick Swap) |
| Roles and personal data | **8** | three roles with different rights (**3**) · personal data hidden on the server too (**5**) | **BE Done + FE Done** (в V3 расширено до 4 ролей по **Варианту A**: `pii` на `/volunteers` — только `organizer`; `admin` заблокирован на `/volunteers/{id}`) |
| Published schedule | **6** | shifts with their volunteers (**2**) · coverage of each shift (**2**) · total volunteer hours (**2**) | **BE Done + FE Done** (список имён волонтёров, покрытие, часы, Export CSV, Print) |
| Mobile and startup | **4** | starts with a single command from the README (**2**) · comfortable to use on a phone (**2**) | `python3 start.py` + mobile-first UI (`>= 44px`/`50px` тач-таргеты) готовы |
| Stability and code | **4** | doesn't crash on incomplete or messy data (**2**) · readable code, clear README (**2**) | **BE Done + FE Done** (`pytest`, `tsc --noEmit`, `vite build` чисты) |

### Jury Part — 50 баллов (субъективная оценка жюри после 5-минутного демо + 3 мин Q&A)

| Критерий | Баллы | Фокус оценки жюри | Какие требования закрывают |
| --- | --- | --- | --- |
| Real-world usefulness | **12** | «Could it run a real event tomorrow, without major changes?» | M2 (`REQ-M2-01`..`15`) + V3 (`REQ-V3-01`..`08`: мульти-ивент, `admin`, 72ч/24ч подтверждение, жалобы, защита новичков, обучалки) |
| Ease of use | **12** | Координатор делает чекин за секунды без обучения; понятные шаги и ошибки | M1-FE + Quick Swap + QR + V3 (`REQ-V3-04` подсветка незаполненных полей, `REQ-V3-09` карты, `REQ-V3-10` фото координаторов, `REQ-V3-12` опциональный гид) |
| Demo and presentation | **10** | Живое 5-мин демо от импорта до расписания + конкретные ответы | [ufd.md](./ufd.md) (раздел «Сценарий 5-минутного демо» и Playwright-план) |
| Visual design | **8** | Единый и читаемый мобильный UI, крупные кнопки, чёткая иерархия | Дизайн-система `index.css` + `shared/ui/*` (`feat/frontend`), замороженная от перезаписи |
| Originality and extras | **8** | Идеи сверх базовых требований: *QR check-in, notifications, export, quick swaps* | M2 Extras + V3 (`REQ-V3-06` сертификат и buddy-защита, `REQ-V3-07` обучалки + AI-формат, `REQ-V3-09` Google Maps `iframe`, `REQ-V3-11` P2P-биржа замен, `REQ-V3-12` Zip-игра между ивентами) |

---

## 3. Текущие требования — As-Is (M1 + M2 @ `main` `2da40fe`)

> Легенда: **BE Done** — реализовано и покрыто тестами на `main`; **FE Done** — реализовано и собрано на `main`.

### 3.1. M1 Baseline (50/50 Technical Core)

| ID | Требование | Backend | Frontend | Фактический статус / детали |
| --- | --- | --- | --- | --- |
| `REQ-M1-01` | Импорт смен из `ture.csv` (`POST /api/v1/import/shifts`) с валидацией | **BE Done** | **FE Done** | `CsvUploadPanel.tsx` + `ImportReportCard.tsx`; 14 смен, Sat–Sun, сохранение в SQLite. |
| `REQ-M1-02` | Импорт и дедупликация волонтёров из `voluntari.csv` (`POST /api/v1/import/volunteers`) | **BE Done** | **FE Done** | `150 → 120` уникальных; отчёт слияний, `warnings`, автообновление `VolunteersDirectory.tsx` с поиском и фильтрами. |
| `REQ-M1-03` | Парсинг свободного текста доступности (`Disponibilitate`) | **BE Done** | **FE Done** | Статусы `valid`, `unknown`, `out_of_event`, `empty`, показ `availability_raw` и слотов. |
| `REQ-M1-04` | Автораспределение (`POST /api/v1/shifts/auto-assign`) с MRV, `min/max`, `uncovered` | **BE Done** | **FE Done** | Выбор `Keep existing` / `Reset & Reassign All`, сводка `uncovered_shift_ids`, баннер недобора. |
| `REQ-M1-05` | Просмотр смен и фильтры (`GET /api/v1/shifts?day=&post_key=&only_uncovered=`) | **BE Done** | **FE Done** | `ShiftsPage.tsx` + `ShiftCard.tsx` с фильтрами, прогрессом `min/max` и списком назначенных. |
| `REQ-M1-06` | Ручное назначение, снятие и быстрая замена | **BE Done** | **FE Done** | `CandidatePickerModal.tsx` + атомарный `QuickSwapModal.tsx` (`POST .../swap`). |
| `REQ-M1-07` | Мобильный чекин (`present`, `late`, `absent`, `pending`) и пересчёт часов | **BE Done** | **FE Done** | `CheckinShiftsPage.tsx` + `CheckinDetailPage.tsx`: кнопки `>= 50px`, чипы `5/10/15/30/45/60m` + свой ввод, `Reset`, поиск, 3-режимный `QrCheckinModal.tsx`. |
| `REQ-M1-08` | Ролевая модель (`admin`, `organizer`, `coordinator`, `volunteer`, `public`) и сессии | **BE Done** | **FE Done** | `LoginPage.tsx` + `AppShell.tsx`, `Claimable Profile`, 4 роли V3. |
| `REQ-M1-09` | Серверная защита PII (`email`, `all_emails`, `phone`, `age`) | **BE Done** | **FE Done** | Ключ `pii` физически отсутствует для всех кроме `organizer`; SQL `WHERE` при `include_pii_in_search=False` не трогает PII-колонки. |
| `REQ-M1-10` | Публичное расписание (`GET /api/v1/public/schedule`) | **BE Done** | **FE Done** | Список имён волонтёров в каждой смене, KPI покрытия/часов, фильтры, `Export CSV` (с защитой от formula injection) и `@media print`. |
| `REQ-M1-11` | Личное расписание волонтёра (`GET /api/v1/volunteer/my-schedule`) | **BE Done** | **FE Done** | `MySchedulePage.tsx`: ближайшая смена, часы, бейджи, QR-пропуск `volcheck:v1:<id>` и сохранение PNG. |
| `REQ-M1-12` | Постоянное хранилище SQLite и запуск одной командой | **BE Done** | — | `backend/data/event.db`, `VOLUNTEER_DB_PATH`, WAL, `RLock`, `close()`, `python3 start.py`. |

### 3.2. M2 Status (BE Done + FE Done)

| ID | Требование | Backend | Frontend |
| --- | --- | --- | --- |
| `REQ-M2-01` | Ручной CRUD смен (`POST/PATCH/DELETE`, конфликты `409`, `archived`) | **BE Done** (`m2_organizer`) | **FE Done** (`ShiftCrudModal.tsx`) |
| `REQ-M2-02` | Ручной CRUD волонтёров, ручное слияние, бейдж `< 18` (`organizer` only) | **BE Done** (`m2_organizer`) | **FE Done** (`VolunteerCrudModal.tsx`, `ManualMergeModal.tsx`) |
| `REQ-M2-03` | Подтверждённый сброс ивента (`POST /api/v1/event/reset`) | **BE Done** (`m2_organizer`) | **FE Done** (`EventResetModal.tsx`) |
| `REQ-M2-04` | Статистика организатора и экспорт `timesheet.csv` / `schedule.csv` | **BE Done** (`m2_organizer`) | **FE Done** (`StatsOverviewPanel.tsx`) |
| `REQ-M2-05` | `Claimable Profile` (`volunteer-login`, `demo-volunteers`) | **BE Done** (`m2_organizer`) | **FE Done** (`LoginPage.tsx`) |
| `REQ-M2-06` | Атомарный `Quick Swap` + `swap-candidates` без PII + `event_log` | **BE Done** (`m2_live`) | **FE Done** (`QuickSwapModal.tsx`) |
| `REQ-M2-07` | Самозапись волонтёра на открытые смены (TOCTOU-safe под `RLock`) | **BE Done** (`m2_live`) | **FE Done** (`MySchedulePage.tsx`) |
| `REQ-M2-08` | Отказ волонтёра от смены (запрет после чекина `409 CHECKIN_LOCKED`) | **BE Done** (`m2_live`) | **FE Done** (`MySchedulePage.tsx`) |
| `REQ-M2-09` | Самостоятельное обновление доступности (защита активных слотов) | **BE Done** (`m2_live`) | **FE Done** (`MySchedulePage.tsx`) |
| `REQ-M2-10` | Walk-in заявка (`POST /volunteers/apply`) с привязкой дублей и отзывом | **BE Done** (`m2_live`) | **FE Done** (`WalkInApplyModal.tsx`) |
| `REQ-M2-11` | Офлайн QR Check-in (строго `volcheck:v1:<id>`, без PII) | — (клиентский) | **FE Done** (`QrCheckinModal.tsx`, `MySchedulePage.tsx`) |
| `REQ-M2-12` | Офлайн In-App уведомления и `GET /api/v1/events/log` (без PII) | **BE Done** (`m2_live`) | **FE Done** (`NotificationsDrawer.tsx`) |
| `REQ-M2-13` | Двухшаговый импорт CSV `replace`/`merge` (`Preview → Resolve → Apply`) | **BE Done** (`m2_organizer`) | **FE Done** (`CsvMergeModal.tsx`) |
| `REQ-M2-14` | Очередь «Требуют внимания» (`Action Required`) | **BE Done** (`m2_organizer`) | **FE Done** (`ActionRequiredTab.tsx`) |
| `REQ-M2-15` | Живое покрытие (`active_count`, `is_understaffed_live`) и заморозка чекинов | **BE Done** (`m2_organizer`) | **FE Done** (`ShiftsPage.tsx`, `CheckinDetailPage.tsx`) |

> **Статус V3:** Все волны **V3 Волны 1–3 (`REQ-V3-01`..`REQ-V3-12`) — BE Done + FE Done** на `main @ 2da40fe` (PR #7–#15), включая автопривязку Варианта A во всех 4 точках создания волонтёров, мульти-ивент резолв волонтёров, `all_events=true` для уведомлений, Google Maps `output=embed` + профили штаба (`v3_maps_profiles`), P2P-биржу замен и ежедневную Zip-головоломку с отключаемым онбординг-гидом (`v3_community`).

---

## 4. Требования V3 Multi-Event & 4-Role Platform — реализованы в Волнах 1–3

Принцип приоритизации: **сложные и объёмные идеи не отбрасываются, а упорядочиваются от фундамента к надстройкам** — сначала тяжёлые миграции схемы, ролей и аккаунтов (Волна 1), затем продуктовое ядро доверия, обучения и уведомлений (Волна 2), затем визуально-операционные и комьюнити-расширения (Волна 3).

### Соответствие исходных идей команды (№1–№15)

| № идеи | Краткое содержание | Требование V3 / M2 | Волна |
| --- | --- | --- | --- |
| 1 | Google Maps (`iframe` без API-ключа + офлайн-fallback) | `REQ-V3-09` | V3 Волна 3 |
| 2.0 | Вкладка уведомлений для каждой роли (только релевантное) | `REQ-M2-12` + `REQ-V3-08` | Phase 0 → V3 Волна 2 |
| 2 | Подтверждение за 72ч (`confirmation`) и напоминание за 24ч | `REQ-V3-08` | V3 Волна 2 |
| 3 | Уведомления организаторам и координаторам о недоборе / переборе | `REQ-V3-08` | V3 Волна 2 |
| 4 | Поисковая система мероприятий для волонтёров | `REQ-V3-03` | V3 Волна 1 |
| 5 | Досье волонтёра с защитой новичков (разные виды для организатора и коллег) | `REQ-V3-06` | V3 Волна 2 |
| 6 | Игра (как LinkedIn Zip) для волонтёров между ивентами | `REQ-V3-12` | V3 Волна 3 |
| 7 | Маскот-гид + обучалка для новичков (отключаемый, без помех чекину) | `REQ-V3-12` *(база в `Mascot.tsx`)* | V3 Волна 3 |
| 8 | Редактирование мероприятия и подсветка незаполненных полей | `REQ-V3-04` | V3 Волна 1 |
| 9 | Ручной перебор конфликтующих CSV-записей | `REQ-M2-13` | M2 (готово) |
| 10 | Анонимные добровольные обучалки (+ формат для генерации ИИ) | `REQ-V3-07` | V3 Волна 2 |
| 11 | Фото организаторов и координаторов и инфо о курируемых ивентах | `REQ-V3-10` | V3 Волна 3 |
| 12 | Разделение **`admin`** и **`organizer`** (изоляция по курируемым ивентам) | `REQ-V3-02` | V3 Волна 1 |
| 13 | Устав и анонимные жалобы (вкл. жалобы организаторов на `admin`) | `REQ-V3-05` | V3 Волна 2 |
| 14 | Система замены и выбора волонтёров (P2P-биржа поверх Quick Swap) | `REQ-M2-06` + `REQ-V3-11` | Phase 0 → V3 Волна 3 |
| 15 | Аккаунты платформы (вкл. массовый CSV-импорт) создаёт только `admin` (**Вариант A**) | `REQ-V3-02` | V3 Волна 1 |

---

### V3 Волна 1 — Фундаментальные миграции (Мульти-ивент + `admin` + Аккаунты)

- **`REQ-V3-01` — Миграция БД и сервисов на мульти-ивент (`events` + `evt_default`):**
  - Вводится таблица `events` и сидируется прозрачный ивент по умолчанию `evt_default`, к которому автоматически привязываются все существующие данные M1/M2.
  - Колонка `event_id TEXT NOT NULL DEFAULT 'evt_default'` добавляется в `shifts`, `volunteers`, `assignments`, `import_previews`, `event_log`, `notifications`.
  - Все существующие маршруты `/api/v1/*` при отсутствии `?event_id=` работают с `evt_default` — **70 существующих тестов и менторская проверка проходят без изменений**.
  - Организатор (`organizer`) и координатор (`coordinator`) видят и изменяют **строго только назначенные им ивенты** (`event_staff`).
- **`REQ-V3-02` — 4-ролевая модель (`admin` / `organizer` / `coordinator` / `volunteer`) и таблица `accounts` (Вариант A):**
  - **`admin`** (представитель головной организации) имеет **эксклюзивный** контроль над платформенными аккаунтами (`accounts`): создание, редактирование, блокировка (`suspended`), назначение ролей (`admin`, `organizer`, `coordinator`, `volunteer`), **массовый CSV-импорт аккаунтов** (`POST /api/v1/admin/accounts/import`) и **продвижение в 1 клик** непривязанных гостевых записей из списка участников ивента в полноценные аккаунты (`POST /api/v1/admin/events/{event_id}/volunteers/{volunteer_id}/promote-account`).
  - **`organizer`** не может создавать, редактировать или блокировать платформенные аккаунты и менять роли. В рамках **Варианта A** он сохраняет существующий `POST /api/v1/import/volunteers` **строго внутри своего ивента**: строки CSV автоматически связываются с существующими `accounts` по нормализованному email/телефону (`account_link_status="linked"`), а отсутствующие в `accounts` попадают как **гостевые записи участия только этого ивента** (`account_link_status="unlinked"`, без создания платформенного аккаунта).
  - **Инвариант PII хакатона (8 б.):** `pii` (`email`, `all_emails`, `phone`, `age`, `is_minor`) на `/api/v1/volunteers` по-прежнему возвращается **исключительно роли `organizer`** и строго в границах его курируемых ивентов. `admin` управляет аккаунтами и модерацией, не получая доступа к чужим ивент-анкетам/возрасту на операционных эндпоинтах волонтёров.
- **`REQ-V3-03` — Каталог и поисковая система мероприятий для волонтёров:**
  - `GET /api/v1/events` поддерживает поиск по названию/описанию, фильтр по городу/локации, датам/дням недели, категории, статусу (`published` / `draft` / `archived`) и тегу **`beginner_friendly`** («подходит для новичков»).
  - Волонтёр может записаться на открытое мероприятие (`POST /api/v1/events/{event_id}/enroll`) и отменить запись (`DELETE /api/v1/events/{event_id}/enroll`, запрещено при наличии чекинов `409 HAS_CHECKINS`).
- **`REQ-V3-04` — Редактирование карточки мероприятия и подсветка незаполненных полей:**
  - Полный CRUD ивентов (`POST/PATCH/DELETE /api/v1/events`) + публикация/одобрение админом (`POST /api/v1/admin/events/{event_id}/approve`) и назначение команды штаба (`PUT /api/v1/events/{event_id}/staff`).
  - Сервер вычисляет `missing_fields: string[]` и `completeness_percent: int` (подсвечивает отсутствующие описание, дату/дни, адрес/координаты карты, точку сбора, описания постов, назначенных координаторов, недоукомплектованные смены), а UI явно показывает чеклист заполнения.

### V3 Волна 2 — Доверие, устав, досье, обучалки и умные уведомления

- **`REQ-V3-05` — Устав платформы (Code of Conduct) и анонимные жалобы с защитой от самомодерации:**
  - Версионированный устав (`GET /api/v1/charter`, редактируется только `admin` через `PUT /api/v1/admin/charter`).
  - Анонимная подача жалоб (`POST /api/v1/complaints`):
    - Волонтёры (и персонал) могут анонимно пожаловаться на `organizer` или `coordinator` → попадает в очередь `admin`.
    - **На `admin` могут жаловаться только `organizer`** → запись сохраняется **append-only** (нельзя удалить или перезаписать), **физически скрыта от того `admin`, на которого подана жалоба** (`403 SELF_MODERATION_FORBIDDEN`), и видна только другим `admin` / `super_admin`.
    - В ответах чтения жалоб никогда не возвращается личность отправителя (хранится только крипто-хеш для антиспама/rate-limit, не раскрываемый в API).
- **`REQ-V3-06` — Кросс-ивент досье волонтёра с защитой новичков и сертификатом:**
  - Вместо оценок/звёздочек (которые отсеивают новичков) используются нейтральные уровни опыта: **`newcomer` / `active` / `mentor`** + количество подтверждённых ивентов, суммарные часы и добровольно открытые бейджи пройденных обучалок.
  - Программы/подсказки для новичков: тег `beginner_friendly` у ивента и мягкая подсказка баланса «Наставник + Новичок» в планировщике смен.
  - **Два разных представления (`GET /api/v1/volunteers/{volunteer_id}/dossier`):**
    - *Для других волонтёров / публично в комьюнити:* имя, аватар, уровень (`newcomer`/`active`/`mentor`), суммарные часы, открытые бейджи обучалок (0 PII и 0 заметок организаторов).
    - *Для организатора (только по участникам его ивента):* то же + история и заметки **строго в рамках его мероприятий** (чужие ивенты не раскрываются) и PII только при наличии связи с его ивентом.
  - Скачиваемый/печатный **Сертификат подтверждённых часов** (`GET /api/v1/volunteer/me/certificate`).
- **`REQ-V3-07` — Анонимные добровольные обучалки (+ формат для ИИ-генерации):**
  - Единый документированный JSON/Markdown-формат урока (заголовок, категория, длительность, слайды/карточки, опциональный мини-квиз), пригодный для генерации отдельным ИИ-скиллом/промптом.
  - `admin` публикует обучалки сразу; `organizer` создаёт черновики и отправляет на премодерацию `admin` (`draft → pending_approval → published | rejected`).
  - Прохождение полностью добровольное и **анонимное** (по умолчанию в статистике виден только агрегат завершений; показ бейджа «Прошёл» в досье — строго по явному согласию `show_badge: true`).
- **`REQ-V3-08` — Релевантная вкладка уведомлений, 72ч Confirmation, 24ч напоминания и алерты штаба:**
  - Вкладка уведомлений для каждой роли (расширяет `m2_live` фильтрами `event_id` и `category`: в приложении показывается только оперативное по сменам/действиям; для почтовой рассылки предусмотрена кнопка копирования дайджеста / `mailto:`).
  - Статус подтверждения на назначении: **`unconfirmed` → `confirmed` | `declined`** + триггеры **`72h confirmation`** и **`24h reminder`** (`POST /api/v1/shifts/{shift_id}/reminders`, плюс идемпотентный ответ волонтёра `POST /api/v1/volunteer/shifts/{shift_id}/confirm`). При `declined` смена сразу подсвечивается как требующая замены и шлёт алерт курирующим организатору и координаторам.
  - Таргетированные алерты организаторам и координаторам конкретного ивента при наборе, падении ниже `min_volunteers` (недобор) и попытке/достижении `max_volunteers` (полная смена / защита от перебора).

### V3 Волна 3 — Карты, профили персонала, P2P-замены и комьюнити

- **`REQ-V3-09` — Google Maps `iframe` (0 API-ключей) + офлайн-fallback:**
  - Встраивание точки мероприятия и выбранного поста через стандартный `https://maps.google.com/maps?q=<query_or_lat_lng>&z=15&output=embed` (работает как YouTube `iframe`, без ключей и биллинга).
  - Рядом всегда отображаются текстовый адрес, точка сбора (`assembly_point`) и ссылка «Открыть в Google Maps» на случай отсутствия интернета. На мобильных возможна ленивая загрузка `iframe` по клику.
- **`REQ-V3-10` — Публичные профили и фото организаторов и координаторов:**
  - Карточка штаба (`avatar_url`, имя, роль, короткое био, список курируемых мероприятий и постов, точка сбора) на страницах мероприятий и смен волонтёра — отвечает на вопрос новичка «к кому подойти на месте». Никакого PII волонтёров.
- **`REQ-V3-11` — Peer-to-Peer «Биржа замен» (Swap Board) поверх Quick Swap:**
  - Волонтёр со сменой `checkin_status == pending` может выставить слот на замену (`POST /api/v1/volunteer/shifts/{shift_id}/swap-request`) вместо полного отказа.
  - Подходящие по доступности и без пересечений волонтёры видят запрос в `GET /api/v1/volunteer/swap-requests` и могут подхватить смену в 1 клик (атомарная замена под `RLock` через существующий механизм M2 `Quick Swap`, запись в `event_log`, уведомления обеим сторонам и координатору).
- **`REQ-V3-12` — Меживентная мини-игра (LinkedIn Zip-стиль) и опциональный гид/маскот:**
  - Ежедневная головоломка «Соедини все посты одним маршрутом» (стиль LinkedIn Zip) в отдельной вкладке **Community**, полностью изолированная от рабочих экранов чекина/расписания, для удержания волонтёров между ивентами.
  - Ненавязчивый, полностью отключаемый онбординг-тур (3 шага) для новичков на базе существующего маскота-пчелы (`Mascot.tsx`) + кнопка `?` в шапке; никогда не блокирует мобильный чекин координатора.

---

## 5. Матрица обратимости действий (Action ↔ Reverse Action)

| Прямое действие | Обратное / парное действие | Статус |
| --- | --- | --- |
| `POST /auth/login` (вход) | `POST /auth/logout` (отзыв токена) | **M1** |
| `POST /import/shifts` / `volunteers` | Редактирование/удаление (`REQ-M2-01/02`), `POST /event/reset` (`REQ-M2-03`) | **M2** |
| `POST /shifts/auto-assign` | Повторный запуск с `reset_existing: true` (с заморозкой чекинов в M2) + снятие | **M1/M2** |
| `POST /shifts/{id}/assignments` | `DELETE /shifts/{id}/assignments/{vol_id}` или Quick Swap `A → B` | **M1/M2** |
| `PUT .../checkin` (`present/late/absent`) | Повторный `PUT .../checkin` со статусом `pending` | **M1** |
| Самозапись волонтёра (`REQ-M2-07`) | Отказ до чекина (`REQ-M2-08`) | **M2** |
| Walk-in заявка (`REQ-M2-10`) | Отзыв заявки волонтёром / удаление организатором | **M2** |
| Доимпорт CSV `merge` (`REQ-M2-13`) | `Preview → Resolve` (`skip/overwrite/merge_fields/create_new`), отмена автосклейки | **M2** |
| Создание/выдача аккаунта `admin` (`REQ-V3-02`) | Редактирование роли / блокировка `suspended` (и разблокировка) | **V3 W1** |
| Продвижение гостевой записи в аккаунт (`REQ-V3-02`) | Деактивация аккаунта (`suspended`) без потери истории ивента | **V3 W1** |
| Запись волонтёра на мероприятие (`REQ-V3-03`) | Отмена записи `DELETE /events/{id}/enroll` (до чекина) | **V3 W1** |
| Отправка обучалки на модерацию (`REQ-V3-07`) | `approve` / `reject` админом; возврат в `draft` / снятие с публикации | **V3 W2** |
| Показ бейджа обучалки в досье (`REQ-V3-07`) | Отключение `show_badge: false` (снова полностью анонимно) | **V3 W2** |
| Подтверждение смены 72ч (`confirmed`) | Отказ (`declined`) / создание заявки на замену (`swap-request`) | **V3 W2** |
| Подача жалобы (`REQ-V3-05`) | Смена статуса рассмотрения другим `admin` (`open → reviewing → resolved`); *удаление жалоб на `admin` запрещено (append-only)* | **V3 W2** |
| Публикация заявки в P2P-бирже (`REQ-V3-11`) | Отмена заявки `DELETE /swap-requests/{id}` (до принятия) | **V3 W3** |
| Открытие онбординг-тура / мини-игры (`REQ-V3-12`) | Пропуск / скрытие тура; сброс текущей сетки головоломки | **V3 W3** |

### Out of Scope и осознанные ограничения

- **Обратная совместимость через `evt_default` (вместо старого ограничения «только 1 ивент»):** мульти-ивент перенесён в **V3 Волну 1**, но строго через аддитивный `event_id` со значением по умолчанию `evt_default`, чтобы существующие M0/M1/M2 контракты и проверки менторов работали без изменений.
- **Обязательные внешние SMTP/SMS/Telegram-шлюзы и платные API:** не требуются (ключей и интернета может не быть на защите). Вместо Google Maps JS API используется бесплатный `output=embed` `iframe` с офлайн-fallback; вместо SMTP — in-app уведомления + копируемый дайджест/`mailto:`.
- **Внешние СУБД и ORM** (PostgreSQL, Redis, SQLAlchemy, Alembic): нарушают требование запуска одной командой без Docker/сервисов.
- **Конфликтующая модель ролей (отмена `organizer`-PII):** запрещена — переворот прав, отбирающий у `organizer` доступ к PII или импорту списка участников своего ивента, сломает 8+10 технических баллов хакатона.

---

## 6. Нефункциональные требования и архитектурные инварианты

1. **Безопасность PII (серверный уровень):** ключ `pii` (`email`, `all_emails`, `phone`, `age`, `is_minor`) возвращается **исключительно** для `role == "organizer"` и (в V3) строго по волонтёрам курируемых им мероприятий. В `admin`-списках модерации, `coordinator`, `volunteer`, `public`, QR-кодах, уведомлениях, жалобах, картах, профилях персонала и мини-игре PII отсутствует.
2. **Офлайн и ноль платных зависимостей:** Python 3.10+ stdlib `sqlite3`, без обязательных облачных API.
3. **Запуск одной командой:** `python3 start.py` (Linux/macOS) и `python start.py` (Windows).
4. **Windows file-lock safety:** соединения `SQLiteRepository` корректно закрываются (`close()`); `pytest` никогда не пишет в `backend/data/event.db`.
5. **Мобильный UX:** интерактивные цели `>= 44px`, ноль горизонтального скролла на `360–430px`.
6. **Стабильность `main` + Playwright:** каждая волна мержится через PR только с зелёными `pytest -v`, `npx tsc --noEmit`, `npm run build` и проверочным Playwright-сценарием.

### Системные архитектурные инварианты (M2 + V3)

| Область | Инвариант | Механизм защиты |
| --- | --- | --- |
| **Обратная совместимость (`evt_default`)** | Все 15 M0/M1 и все M2 маршруты работают без передачи `event_id`. | Прозрачный `DEFAULT_EVENT_ID = "evt_default"` и дефолтные колонки `event_id TEXT NOT NULL DEFAULT 'evt_default'`. |
| **Вариант A (`accounts` vs `volunteers`)** | Платформенные аккаунты контролирует строго `admin`; организатор не может создавать аккаунты, но сохраняет импорт списка участников своего ивента. | Раздельные таблицы `accounts` (`admin`-only мутации + bulk CSV import) и ивент-ростер `volunteers` (`account_id` nullable, `account_link_status = linked \| unlinked`). |
| **Изоляция 4 ролей и кросс-ивент PII** | `organizer` не видит чужие ивенты и чужой PII; `admin` не получает операционный `pii` волонтёров. | `EventContextPort.require_event_access(user, event_id)` + привязка в `event_staff`; `pii` на `/volunteers` только для `organizer` этого ивента. |
| **Анонимные жалобы и анти-самомодерация** | Жалоба на `admin` не может быть прочитана или удалена самим объектом жалобы. | Append-only запись для `target_role='admin'`, `403 SELF_MODERATION_FORBIDDEN`, отсутствие `reporter_id` в ответах API (только `reporter_hash` для rate-limit). |
| **Защита новичков и анонимность обучалок** | Досье не отсеивает новичков рейтингом; прохождение обучалок не принуждает раскрывать прогресс. | Нейтральные уровни `newcomer / active / mentor`, подсказка баланса «Наставник + Новичок», флаг `show_badge` по умолчанию `false`. |
| **Каскадная целостность и TOCTOU** | Гонка за последнее место, смена или P2P-замену не превышает `max_volunteers` и не теряет чекины. | Проверки и запись выполняются в одной SQLite-транзакции под `RLock` (`BEGIN IMMEDIATE` + `SAVEPOINT`), `archived` вместо удаления при наличии чекинов. |
| **Офлайн-устойчивость карт** | Отсутствие интернета не ломает страницу мероприятия или смены. | Бесплатный Google Maps `output=embed` `iframe` + текстовый адрес, точка сбора и внешняя ссылка `Open in Google Maps`. |

---

## 7. Цикл волн и PR

| Фаза / Волна | Ветка (ориентир) | Состав | Изменяет `/api/v1`? | Статус |
| --- | --- | --- | --- | --- |
| **Phase 0 (финал M2)** | `feat/m2-fe-upgrade` | Подключение готового M2-бэкенда к UI (без правки `index.css` / `shared/ui/`) | Нет | **Done (`main`)** |
| **Phase 1 (Docs Sync)** | `main` *(только `docs/`)* | Синхронизация `requirements.md`, `ufd.md`, `backend-contracts.md`, `api-contract.md` под V3 и **Вариант A** | Документация | **Done (`main`)** |
| **V3 Волна 1 (Фундамент)** | `feat/v3-w1-*` (PR #7–#9) | `REQ-V3-01`..`04`: мульти-ивент (`events`, `evt_default`), 4 роли (`admin`) и `accounts` (**Вариант A** + bulk CSV import + promote), каталог/поиск мероприятий, редактирование карточки и `missing_fields` | Да (аддитивно) | **Done (`main`)** |
| **V3 Волна 2 (Ядро платформы)** | `feat/v3-w2-*` (PR #10–#12) | `REQ-V3-05`..`08`: устав и анонимные жалобы (append-only для `admin`), досье с защитой новичков и сертификат, добровольные анонимные обучалки + модерация + AI-формат, 72ч/24ч уведомления и алерты штаба | Да (аддитивно) | **Done (`main`)** |
| **V3 Волна 3 (UX и комьюнити)** | `feat/v3-w3-*` (PR #13–#15) | `REQ-V3-09`..`12`: Google Maps `iframe` + fallback, фото/профили персонала, P2P-биржа замен, ежедневная Zip-игра + отключаемый онбординг-гид | Да (аддитивно) | **Done (`main @ 2da40fe`)** |
| **Nordic Spruce Design & Hygiene** | `feat/app-mode-seed`, `feat/contract-verification`, `feat/nordic-spruce-design` (PR #16–#19) | `APP_MODE=demo\|clean`, `scripts/check_contracts.py` (5/5 gates), дизайн-система `Nordic Spruce Almanac` + фикс фокуса `Modal`/`Drawer` | Частично (`GET /system/mode`) | **Done (`main @ 858e00c`)** |
| **V4 Hardening, Privacy, Comms & Covers** | `feat/v4-backend-hardening` (Contract 16, **мержить первым**) + `feat/v4-frontend-ux` (Contract 17, **мержить вторым**) | `V4-R1`..`V4-R9`: приватный Public Schedule (без имён/инициалов), единый переключатель снега, `admin`-навигация и поиск по постам, хронология фикстур, рабочий выбор демо-волонтёра, стабильные модалки и ролевая `AccountCrudModal`, opt-in `invited` + защита при снятии, `EmailService` (`outbox` / `smtp`), необязательные обложки мероприятий | Да (аддитивно + приватность Public) | **Planned (Contracts 16 & 17)** |

**Правило процесса:** 1 PR = 1 законченный инкремент с проверками (`pytest -v`, `tsc --noEmit`, `npm run build`, Playwright-сценарий). Новые эндпоинты сначала согласуются в [api-contract.md](./api-contract.md) и [backend-contracts.md](./backend-contracts.md), затем нарезаются на исполнительные контракты.

---

## 8. Требования V4 — Hardening, Privacy, Comms & Event Covers (целевой цикл после `858e00c`)

Зафиксированные решения по итогам ручного ревью и проверки `Nordic Spruce Almanac` (`main @ 858e00c`). Реализуются двумя параллельными ветками без пересечения по файлам: [16-v4-backend-hardening-and-comms.md](./contracts/16-v4-backend-hardening-and-comms.md) и [17-v4-frontend-ux-and-comms.md](./contracts/17-v4-frontend-ux-and-comms.md).

- **`V4-R1` — Приватность Public Schedule (без имён и без инициалов):** анонимный `GET /api/v1/public/schedule` физически скрывает имена волонтёров, инициалы, индивидуальный `checkin_status` и личные `worked_hours` (`roster_redacted: true`, `assignments: []`). Публично видны только смены, посты, время, счётчики покрытия (`assigned_count`/`min_volunteers`/`max_volunteers`) и общие часы мероприятия. Авторизованные пользователи (`volunteer`/`coordinator`/`organizer`/`admin`) видят имена сокомандников (по-прежнему 0 PII). Эндпоинт `GET /api/v1/volunteers/{volunteer_id}/dossier` остаётся строго закрытым без токена (`401`). Поддерживаются фильтры `event_id` и `all_events=true`.
- **`V4-R2` — Единый переключатель снега (`Winter Mode ↔ Standard Mode`):** отдельная кнопка `Pause snow` и состояние `snowPaused` полностью удаляются. Остаётся один надёжный тумблер темы (`newyear` всегда плавно запускает снег при отсутствии системного `prefers-reduced-motion: reduce`; `standard` — чистый дневной режим без `<canvas>`). Повторное переключение `standard → newyear` гарантированно перезапускает анимацию с первого клика.
- **`V4-R3` — Навигация `admin` и поиск по постам по мероприятиям:** в верхнем меню `admin` ссылка `Schedule` заменяется на `Complaints` (`/admin/complaints`). На `/schedule` метрики явно подписываются **`Event Planned Hours`** и **`Event Worked Hours`**, добавляются выбор мероприятия (`All events` + опубликованные события) и переключатель группировки **`By Event` / `By Day`**. В `GET /api/v1/events` и на `/events` добавляется фильтр по посту (`post`).
- **`V4-R4` — Хронологическая согласованность демо-фикстур и блокировка прошедших смен:** в `mock_fixtures.py` / `sqlite_repo.py` все предзагруженные смены со статусом `checkin_status != pending` имеют `confirmation_status="confirmed"` и `confirmed_at`; у демо-волонтёра `v_001` выдержан корректный таймлайн (более ранняя утренняя смена — `PRESENT + confirmed`, более поздняя/будущая — `PENDING + invited`). При этом сохраняются все агрегаты M0 (`total_shifts=14`, `covered_shifts=4`, `uncovered_shifts=10`, `unique_assigned_volunteers=16`, `total_planned_hours=102.0`, `total_worked_hours=15.75`, `v_001`: 2 смены / `8.0ч` план / `4.0ч` факт). Кнопки `Confirm`/`Decline`/`Drop` скрываются в UI и блокируются на сервере (`409`) для любых смен с `checkin_status != "pending"` или прошедшего мероприятия (`end_date < today`).
- **`V4-R5` — Рабочий выбор демо-волонтёра:** `POST /api/v1/auth/login` принимает опциональное поле `volunteer_id` (обрабатывается **строго** при `APP_MODE=demo` и `username == "volunteer"`). Выбор волонтёра в выпадающем списке на `/login` сразу открывает профиль выбранного волонтёра в 1 клик. В `APP_MODE=clean` параметр игнорируется/не раскрывается.
- **`V4-R6` — Стабильность модалок и ролевая форма `AccountCrudModal`:** устраняется «уплывание» окна вниз при добавлении элементов в `CandidatePickerModal` и `EventStaffModal` (фоновое/оптимистичное обновление без схлопывания списка в `<LoadingState>`, закреплённая шапка/поиск и фиксированная прокручиваемая область списка). Форма `AccountCrudModal` становится ролевой: `Email` и `Phone` доступны для редактирования и в `Create`, и в `Edit`; для `volunteer` скрыты staff-поля `Avatar URL` и `Bio`; для `organizer`/`coordinator`/`admin` показываются `Display name`, `Email`, `Phone`, `Avatar URL`, `Bio` (и `is_super_admin` при создании `admin`).
- **`V4-R7` — Opt-in назначения (`invited`) и защита при снятии со смены:** ручное назначение организатором (`POST /api/v1/shifts/{id}/assignments`) и `auto_assign` переводят назначение в статус **`invited`** (волонтёр видит `Accept Shift` / `Decline` на `/my-schedule`); самозапись волонтёра (`signup`) сразу ставит **`confirmed`**. При `Decline` с `release_slot: true` слот освобождается атомарно. При снятии волонтёра организатором (`DELETE /api/v1/shifts/{id}/assignments/{vol_id}`) запрещается удалять уже отмеченных (`present`/`late` → `409 CHECKIN_LOCKED`), поддерживается причина `reason` (обязательная `>= 5` символов в UI; валидируется на бэкенде при передаче), запись попадает в `event_log`, а волонтёр получает уведомление + email с кнопками **`Find replacement shift`** и **`Contest removal`** (предзаполненная эскалация в `/complaints`).
- **`V4-R8` — Почтовый сервис (`EmailService` на stdlib `smtplib`):** новый модуль `backend/app/v4_email/` (0 новых зависимостей). По умолчанию `EMAIL_MODE=outbox`: все внешние письма (приглашение на смену, снятие с причиной, 72ч/24ч напоминания, обновление статуса жалобы, создание/продвижение аккаунта) сохраняются в SQLite-таблицу `email_outbox` и доступны админу на вкладке `Email Outbox` внутри `/admin/accounts` без интернета и SMTP-ключей. В режиме `EMAIL_MODE=smtp` отправка идёт в фоновом потоке с фиксацией статуса `sent`/`failed` и возможностью `Resend`.
- **`V4-R9` — Необязательные обложки мероприятий (`cover_image_url` + upload):** опциональная колонка `cover_image_url TEXT NOT NULL DEFAULT ''` в таблице `events` (не попадает в `missing_fields`). Редактировать могут только `admin` и курирующий `organizer`. Поддерживаются 4 встроенных оффлайн-пресета в стиле `Nordic Spruce Almanac` (`frontend/public/events/covers/{festival,community,outdoors,conference}.svg`), загрузка файла (`POST /api/v1/events/{id}/cover`, `JPG/PNG/WebP <= 2 MB`, проверка magic bytes, хранение рядом с БД, выдача через `GET /api/v1/events/{id}/cover`, удаление через `DELETE /api/v1/events/{id}/cover`) и валидированный `https://` URL (запрещены `javascript:`, `data:`, `http://`, `..`). Отображение в `aspect-[16/9]` со скрытием при `onError` и чистой типографической карточкой без плейсхолдера, если обложка не задана.

---

## 9. V5 Stretch: Social Media Links (`feat/v5-social-links`, branch-local)

- **`FR-V5-SOCIAL-01` — Ссылки на соцсети для мероприятий, штаба, админов и волонтёров:** единый allowlist ключей (`website`, `instagram`, `facebook`, `linkedin`, `telegram`) для карточек мероприятий (публично), профилей `admin`/`organizer`/`coordinator` (публично на `/staff/:accountId`), админ-управления аккаунтами (все роли) и личных ссылок волонтёра (`PUT /api/v1/volunteer/me/social-links`).
- **`NFR-V5-SOCIAL-01` — Валидация URL и защита от XSS:** принимаются строго `https://` URL с непустым hostname, без пробелов и управляющих символов, длиной `<= 300` символов. `http://`, `javascript:`, `data:` и неизвестные ключи отклоняются (`422 VALIDATION_ERROR`). Клиент повторно проверяет `https://` и рендерит ссылки только с `target="_blank" rel="noopener noreferrer"`.
- **`NFR-V5-SOCIAL-02` — Приватность ссылок волонтёров (PII gating):** ссылки волонтёров относятся к персональным данным — ключ `social_links` полностью отсутствует в `/api/v1/public/schedule`, ответах для `coordinator`, `/api/v1/staff/{id}/profile` и досье для других волонтёров (`peer`). На `/api/v1/volunteers/{volunteer_id}/dossier` возвращается строго для `self`, назначенного `organizer` и `admin`.

## 9. V5 Stretch — Профессиональные навыки волонтёров *(только в ветке `feat/v5-volunteer-skills`)*

> **Примечание:** Описанные ниже требования изолированы в опциональной stretch-ветке `feat/v5-volunteer-skills` ([19-v5-stretch-volunteer-skills.md](./contracts/19-v5-stretch-volunteer-skills.md)) и не коммитятся в `main` до ревью и мержа PR.

- **`FR-V5-SKILLS-01` — Каталог и самостоятельное управление навыками:** волонтёр может указать до `10` операционных навыков из канонического каталога (10 записей: `first_aid`, `translation`, `it_support`, `photography`, `logistics`, `hospitality`, `driving`, `accessibility_support`, `crowd_guidance`, `sound_stage`) либо добавить пользовательский тег (`2..40` символов, без управляющих символов). Ключ нормализуется без учёта регистра и Unicode/румынских диакритик (`ș/ş→s`, `ț/ţ→t`, `ă/â→a`, `î→i`), дубликаты схлопываются. Каталог доступен через `GET /api/v1/skills/catalog`, сохранение — через `PUT /api/v1/volunteer/me/skills` (строго роль `volunteer`).
- **`FR-V5-SKILLS-02` — Поиск организатора/координатора по навыку и бейджи в досье:** `GET /api/v1/volunteers` поддерживает опциональный параметр `?skill=` с точным совпадением нормализованного ключа/лейбла (защищён от wildcard-обхода `%`/`_`) и обновляет `total` до числа отфильтрованных записей. Поле `skills: string[]` добавляется в ответы `GET /api/v1/volunteers`, `GET /api/v1/volunteers/{id}` и `GET /api/v1/volunteers/{id}/dossier` (агрегация по всем связанным записям волонтёра). В UI добавлены карточка `My Skills` на `/my-schedule`, фильтр по навыкам и бейджи (до 4 + `+N`) в `VolunteersDirectory`, а также нейтральные бейджи в `DossierPage`.
- **`NFR-V5-SKILLS-01` — Отсутствие PII и анти-элитизм:** навыки являются строго не-персональными операционными тегами; через `/skills/catalog`, `/volunteer/me/skills`, `?skill=` и досье не раскрываются `email`, `phone`, `age` или `pii` для ролей без права доступа. Сохраняются нейтральные уровни (`newcomer`/`active`/`mentor`) без звёздочек, оценок, рейтингов и лидербордов.
