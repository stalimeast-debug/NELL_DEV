# Requirements — Volunteer Event Coordinator (As-Is M1 & To-Be M2)

Документ фиксирует текущие требования и реальный статус реализации на базе `main` (`2960508`, после мержа PR #2 `feat/m1-integration`), а также целевой бэклог M2 для итеративного развития через отдельные циклы веток и PR.

---

## 1. Назначение и принцип итеративного развития

- **Текущая база (As-Is M1):** бэкенд полностью интегрирован (парсер CSV + `Disponibilitate`, MRV-распределитель, SQLite-хранилище `backend/data/event.db`, 15 контрактированных эндпоинтов `/api/v1` + dev-сброс `POST /api/v1/dev/reset`), фронтенд находится на уровне M0 live-wired заглушек.
- **Целевая эволюция (To-Be M2):** закрытие пробелов фронтенда (M1-FE) и добавление недостающих продуктовых возможностей, которые дают максимальный балл на защите перед жюри (двусторонняя работа организатора и волонтёра, обратимость действий, экспорт, быстрые замены, офлайн QR-чекин и локальные уведомления).
- **Главное правило совместимости:** все изменения `/api/v1` выполняются **строго аддитивно** — замороженные 15 эндпоинтов (см. [api-contract.md](./api-contract.md)) и 57 бэкенд-тестов не ломаются ни на одной волне PR. Новые возможности добавляются новыми маршрутами и опциональными полями.

---

## 2. Привязка к критериям оценки хакатона (100 баллов)

### Technical Part — 50 баллов (проверяется менторами по фиксированному чеклисту)

| Категория | Баллы | Детализация | Текущая зона ответственности |
| --- | --- | --- | --- |
| Import and duplicates | **10** | CSV read without errors (**2**) · duplicates merged correctly (**4**) · availability turned into the right hours (**4**) | BE готов (M1), FE требует полного экрана импорта (M1-FE) |
| Shift assignment | **10** | respects availability (**4**) · respects each shift's min and max (**3**) · flags uncovered shifts (**3**) | BE готов (M1), FE требует ручного назначения и фильтров (M1-FE) |
| Check-in and hours worked | **8** | present / late / absent check-in from a phone (**4**) · hours worked calculated correctly (**4**) | BE готов (M1), FE имеет базовый экран; нужны доработки UX (M1-FE) |
| Roles and personal data | **8** | three roles with different rights (**3**) · personal data hidden on the server too (**5**) | BE готов (M1), проверено тестами и QA |
| Published schedule | **6** | shifts with their volunteers (**2**) · coverage of each shift (**2**) · total volunteer hours (**2**) | BE готов (M1), FE **не показывает список имён волонтёров** (критичный пробел M1-FE) |
| Mobile and startup | **4** | starts with a single command from the README (**2**) · comfortable to use on a phone (**2**) | `python3 start.py` готов; полировка мобильного UI в M1-FE |
| Stability and code | **4** | doesn't crash on incomplete or messy data (**2**) · readable code, clear README (**2**) | BE готов (`57 passed`, `29/29` black-box QA); актуализация README по мере PR |

### Jury Part — 50 баллов (субъективная оценка жюри после 5-минутного демо + 3 мин Q&A)

| Критерий | Баллы | Фокус оценки жюри | Какие требования M2 закрывают |
| --- | --- | --- | --- |
| Real-world usefulness | **12** | «Could it run a real event tomorrow, without major changes?» | `REQ-M2-01`..`05`, `REQ-M2-07`..`10` (CRUD без перезаливки CSV, двусторонняя работа с волонтёрами, корректный вход после импорта) |
| Ease of use | **12** | Координатор делает чекин за секунды без обучения; понятные шаги и ошибки | `REQ-M1-FE-04`, `REQ-M2-06`, `REQ-M2-11` (поиск, кастомное опоздание, Quick Swap, QR-чекин) |
| Demo and presentation | **10** | Живое 5-мин демо от импорта до расписания + конкретные ответы | [ufd.md](./ufd.md) (раздел «Сценарий 5-минутного демо») |
| Visual design | **8** | Единый и читаемый мобильный UI, крупные кнопки, чёткая иерархия | Полировка всех страниц в M1-FE / M2 |
| Originality and extras | **8** | Идеи сверх базовых требований: *QR check-in, notifications, export, quick swaps* | `REQ-M2-04` (export), `REQ-M2-06` (quick swap), `REQ-M2-11` (QR check-in), `REQ-M2-12` (notifications) |

---

## 3. Текущие требования — As-Is (M1 Baseline @ `main` `2960508`)

> Легенда: **BE Done** — реализовано и покрыто тестами на `main`; **FE Stub** — живая M0-заглушка, функционал неполный; **Risk** — выявленный риск на реальных CSV.

| ID | Требование | Backend | Frontend | Фактические пробелы / детали |
| --- | --- | --- | --- | --- |
| `REQ-M1-01` | Импорт смен из `ture.csv` (`POST /api/v1/import/shifts`) с валидацией | **BE Done** (14 смен, Sat–Sun, сохранение в SQLite, сброс старых назначений) | **FE Missing** | В `ImportPage.tsx` нет поля загрузки `ture.csv`. |
| `REQ-M1-02` | Импорт и дедупликация волонтёров из `voluntari.csv` (`POST /api/v1/import/volunteers`) | **BE Done** (150 → 120 уникальных, слияние дублей по email/phone, `warnings`) | **FE Stub** | В `ImportPage.tsx` есть загрузка `voluntari.csv`, но список волонтёров не обновляется после импорта; нет таблицы/карточек, поиска и фильтров. |
| `REQ-M1-03` | Парсинг свободного текста доступности (`Disponibilitate`) | **BE Done** (вкл. `toate zilele`, `every day`, `all days`, `все дни`; статусы `valid`, `unknown`, `out_of_event`, `empty`) | **FE Missing** | Статусы и слоты доступности не отображаются в UI. |
| `REQ-M1-04` | Автораспределение (`POST /api/v1/shifts/auto-assign`) с MRV, приоритетом feasible-смен, `min/max`, `uncovered` | **BE Done** (`74.45 ms` на 14 смен / 120 волонтёров, 0 нарушений) | **FE Stub** | В `ShiftsPage.tsx` захардкожен `reset_existing: false`, нет переключателя сброса, нет списка `uncovered_shift_ids` и `unassigned_volunteers_count`. |
| `REQ-M1-05` | Просмотр смен и фильтры (`GET /api/v1/shifts?day=&post_key=&only_uncovered=`) | **BE Done** | **FE Stub** | В `ShiftsPage.tsx` нет фильтров по дню, посту и флагу `only_uncovered`, нет списка назначенных волонтёров внутри смены. |
| `REQ-M1-06` | Ручное назначение и снятие (`GET /shifts/{id}/candidates`, `POST/DELETE /shifts/{id}/assignments`) | **BE Done** (проверки `409 SHIFT_FULL`, `409 SHIFT_OVERLAP`, `409 ALREADY_ASSIGNED`, `422 NOT_AVAILABLE`) | **FE Missing** | UI для выбора кандидатов, назначения и снятия полностью отсутствует. |
| `REQ-M1-07` | Мобильный чекин (`PUT /shifts/{id}/assignments/{vol_id}/checkin`) и пересчёт часов | **BE Done** (`present`, `late` с дефолтом 15 мин, `absent`, `pending`) | **FE Stub** | В `CheckinDetailPage.tsx` нет кастомного ввода `late_minutes`, нет кнопки сброса в `pending`, нет поиска по имени и фильтра смен в `CheckinShiftsPage.tsx`. |
| `REQ-M1-08` | Ролевая модель (`organizer`, `coordinator`, `volunteer`, `public`) и сессии | **BE Done** (`/auth/login`, `/auth/me`, `/auth/logout`, сохранение в SQLite) | **FE Done (basic)** | В `LoginPage.tsx` есть форма и 3 демо-кнопки; **Risk:** демо-волонтёр жёстко привязан к `volunteer_id = "v_001"` — после импорта реального `voluntari.csv` `/volunteer/my-schedule` может вернуть `404` или чужой профиль. |
| `REQ-M1-09` | Серверная защита PII (`email`, `all_emails`, `phone`, `age`) | **BE Done** (физическое отсутствие ключа `pii` для всех кроме `organizer`; SQL `WHERE` при `include_pii_in_search=False` не трогает PII-колонки, LIKE экранирован) | **FE Partial** | В `ImportPage.tsx` показывается только счётчик `piiCount`, без безопасного рендера полей при наличии `pii`. |
| `REQ-M1-10` | Публичное расписание (`GET /api/v1/public/schedule`) | **BE Done** (смены, волонтёры, покрытие, плановые и отработанные часы, 0 PII) | **FE Stub (критично)** | `PublicSchedulePage.tsx` **не выводит список имён волонтёров** внутри каждой смены (риск потери 2 б. Technical) и не отображает `unique_assigned_volunteers` и фильтры. |
| `REQ-M1-11` | Личное расписание волонтёра (`GET /api/v1/volunteer/my-schedule`) | **BE Done** | **FE Stub** | `MySchedulePage.tsx` показывает смены и часы только в режиме чтения; не выводит `late_minutes` и пустое состояние. |
| `REQ-M1-12` | Постоянное хранилище SQLite и запуск одной командой | **BE Done** (`backend/data/event.db`, `VOLUNTEER_DB_PATH`, WAL, `RLock`, `close()`, `python3 start.py`) | — | Runtime-БД исключена из git (`.gitignore`); `pytest` изолирован в `:memory:`. |

**Фактическая база проверок M1 (из прогона `feat/m1-integration`):**
- `pytest` (`backend/`): **`57 passed, 1 warning in 4.54s`** (6 сьютов: `test_m0_contract.py`, `test_m02_architecture.py`, `test_be1_parser.py`, `test_be2_scheduler.py`, `test_be3_sqlite.py`, `test_m1_backend_e2e.py`).
- Black-box QA (`qa_verification/`, локально, вне git): **`29/29 PASS`**.
- Производительность `auto_assign` на реальных CSV (14 смен / 120 волонтёров): **`74.45 ms`**.
- Live `uvicorn` smoke check (`GET /api/v1/public/schedule`): **`200 OK`**, `pii_leaks=0`.

---

## 4. Целевые требования — To-Be (M2 Backlog по волнам PR)

### Волна 1: M1-FE — Закрытие 50/50 Technical поверх готового `/api/v1`

Не требует изменений бэкенда — использует существующие 15 эндпоинтов из [api-contract.md](./api-contract.md).

- **`REQ-M1-FE-01` — Полный экран импорта и реестр волонтёров (`ImportPage.tsx`):**
  - Загрузка обоих файлов: `ture.csv` (`POST /import/shifts`) и `voluntari.csv` (`POST /import/volunteers`).
  - Детальный отчёт: `raw_volunteer_rows`, `unique_volunteers`, `merged_duplicate_groups`, `availability_breakdown`, раскрывающийся список `warnings`.
  - Автоматическое обновление списка волонтёров после импорта, поиск (`search`), фильтры по `availability_status` и `day`.
  - Отображение `pii` только при наличии ключа в ответе (для `organizer`), без падений и плейсхолдеров для остальных ролей.
- **`REQ-M1-FE-02` — Полноценное управление сменами (`ShiftsPage.tsx`):**
  - Фильтры: `day`, `post_key`, `only_uncovered`.
  - Переключатель `reset_existing` для `Auto-Assign`, отображение `assigned_total`, `uncovered_shift_ids`, `unassigned_volunteers_count`.
  - Раскрытие/модальное окно смены: список назначенных волонтёров со статусом чекина, кнопка снятия (`DELETE /shifts/{id}/assignments/{vol_id}`), панель кандидатов (`GET /shifts/{id}/candidates`) с индикацией `matches_preferred_post` и `current_shifts_count`, кнопка назначения (`POST /shifts/{id}/assignments`).
- **`REQ-M1-FE-03` — Полное публичное расписание (`PublicSchedulePage.tsx`):**
  - Обязательный вывод **списка имён волонтёров** (и их статуса чекина / часов) внутри каждой смены — закрывает 2 б. Technical.
  - Карточки сводки: `covered_shifts/total_shifts`, `uncovered_shifts`, `unique_assigned_volunteers`, `total_planned_hours`, `total_worked_hours`.
  - Фильтры по дню и посту, кнопка ручного обновления.
- **`REQ-M1-FE-04` — Улучшение мобильного чекина (`CheckinShiftsPage.tsx`, `CheckinDetailPage.tsx`):**
  - В `CheckinShiftsPage.tsx`: фильтр по дню и отображение прогресса чекина (например, `5/8 checked in`).
  - В `CheckinDetailPage.tsx`: поиск волонтёра по имени, выбор/ввод `late_minutes` (пресеты `10/15/30` + произвольное число), кнопка сброса в `pending`, понятные состояния пустого списка и `404`.
- **`REQ-M1-FE-05` — Улучшение кабинета волонтёра (`MySchedulePage.tsx`):**
  - Отображение `late_minutes`, `checked_in_at`, дружелюбное пустое состояние при отсутствии смен или ошибке привязки `volunteer_id`.

### Волна 2: M2-A — Ручной CRUD, обратимость и аналитика организатора

| ID | Требование | Ключевая ценность | Аддитивные эндпоинты (черновик) |
| --- | --- | --- | --- |
| `REQ-M2-01` | Ручной CRUD смен: создание, редактирование (`day`, время, `post`, `min/max`) и удаление одной смены без переимпорта CSV | Реальная работа на ивенте (12 б. Jury) | `POST /api/v1/shifts`, `PATCH /api/v1/shifts/{id}`, `DELETE /api/v1/shifts/{id}` |
| `REQ-M2-02` | Ручной CRUD волонтёров: добавление, редактирование доступности/поста/заметок/PII (только `organizer`), удаление | Закрывает правки после закрытия формы и ручное добавление | `POST /api/v1/volunteers`, `PATCH /api/v1/volunteers/{id}`, `DELETE /api/v1/volunteers/{id}` |
| `REQ-M2-03` | Безопасная очистка / сброс данных ивента для `organizer` с явным подтверждением (отдельно от dev-only `/dev/reset`) | Симметрия к импорту CSV; защита от случайного сброса | `POST /api/v1/event/reset` (`organizer`, флаг подтверждения) |
| `REQ-M2-04` | Дашборд статистики организатора (перегруз/простой волонтёров, явка по постам, незакрытые смены) + экспорт табеля часов и расписания в CSV | **Originality (8 б.)** — *export*; удобство организатора | `GET /api/v1/stats/overview`, `GET /api/v1/export/timesheet.csv`, `GET /api/v1/export/schedule.csv` |
| `REQ-M2-05` | Надёжная привязка / выбор реального волонтёра при входе после импорта `voluntari.csv` (без жёсткой зависимости от `v_001`) | Устраняет риск `404` на демо после импорта реальных данных | Расширение `/api/v1/auth/login` (демо-вход по имени/email для роли `volunteer` или fallback на первого существующего волонтёра) |

### Волна 3: M2-B — Двустороннее взаимодействие Организатор ↔ Волонтёр и Quick Swap

| ID | Требование | Ключевая ценность | Аддитивные эндпоинты (черновик) |
| --- | --- | --- | --- |
| `REQ-M2-06` | **Quick Swap (быстрая замена в 1 клик):** атомарная замена волонтёра на подходящего кандидата прямо из смены или сразу после отметки `absent` | **Originality (8 б.)** — *quick swaps*; **Ease of use (12 б.)** | `POST /api/v1/shifts/{id}/swap` (`{ out_volunteer_id, in_volunteer_id }`, `organizer`/`coordinator` без PII) |
| `REQ-M2-07` | Самозапись волонтёра на открытые (`uncovered`) смены с серверной проверкой доступности, перекрытий и `max_volunteers` | Двусторонняя модель вместо read-only | `GET /api/v1/volunteer/open-shifts`, `POST /api/v1/volunteer/shifts/{id}/signup` |
| `REQ-M2-08` | Отказ волонтёра от назначенной смены / запрос замены (с причиной и предупреждением организатору) | Обратное действие к самозаписи и назначению | `POST /api/v1/volunteer/shifts/{id}/drop` |
| `REQ-M2-09` | Обновление волонтёром своей доступности (добавление/изменение/удаление окон времени) | Закрывает кейс «освободилось окно в воскресенье» | `PUT /api/v1/volunteer/me/availability` |
| `REQ-M2-10` | Лёгкая саморегистрация нового волонтёра (walk-in форма) + отзыв заявки | Закрывает кейс «новый волонтёр пришёл в день ивента» | `POST /api/v1/volunteers/apply`, `DELETE /api/v1/volunteer/me/application` |

### Волна 4: M2-C — Офлайн-экстра для жюри

| ID | Требование | Ключевая ценность | Аддитивные эндпоинты (черновик) |
| --- | --- | --- | --- |
| `REQ-M2-11` | **Офлайн QR Check-in:** QR-бейдж в кабинете волонтёра (`volunteer_id` + опциональный `shift_id`, без PII в QR) + сканер/ввод кода координатором | **Originality (8 б.)** — *QR check-in*; вау-эффект на демо | `POST /api/v1/checkin/qr` (или резолв через существующий `PUT .../checkin`) |
| `REQ-M2-12` | **Офлайн In-App уведомления (SQLite):** волонтёр получает уведомления о назначении/замене/чекине; организатор — об отказах, заявках и `uncovered`-сменах | **Originality (8 б.)** — *notifications* без внешних API и интернета | `GET /api/v1/notifications`, `POST /api/v1/notifications/{id}/read`, `POST /api/v1/notifications/read-all` |

---

## 5. Матрица обратимости действий (Action ↔ Reverse Action)

| Прямое действие | Обратное / парное действие | Статус |
| --- | --- | --- |
| `POST /auth/login` (вход) | `POST /auth/logout` (выход, отзыв токена) | **M1** |
| `POST /import/shifts` (импорт смен) | Редактирование/удаление смены (`REQ-M2-01`), очистка ивента (`REQ-M2-03`) | **M2-A** *(в M1 только dev `/dev/reset`)* |
| `POST /import/volunteers` (импорт волонтёров) | Редактирование/удаление волонтёра (`REQ-M2-02`), очистка ивента (`REQ-M2-03`) | **M2-A** *(в M1 только dev `/dev/reset`)* |
| `POST /shifts/auto-assign` (автораспределение) | Повторный запуск с `reset_existing: true` + ручное снятие | **M1 (BE)** / **M1-FE** |
| `POST /shifts/{id}/assignments` (ручное назначение) | `DELETE /shifts/{id}/assignments/{vol_id}` (снятие) | **M1 (BE)** / **M1-FE** |
| `POST /shifts/{id}/assignments` (назначение A) | Quick Swap `A → B` (`REQ-M2-06`) | **M2-B** |
| `PUT .../checkin` (`present` / `late` / `absent`) | Повторный `PUT .../checkin` со статусом `pending` (сброс отметки и часов) | **M1 (BE)** / **M1-FE** |
| Самозапись волонтёра на открытую смену (`REQ-M2-07`) | Отказ волонтёра от смены / запрос замены (`REQ-M2-08`) | **M2-B** |
| Walk-in заявка нового волонтёра (`REQ-M2-10`) | Отзыв заявки волонтёром / удаление организатором | **M2-B** |
| Добавление окна доступности (`REQ-M2-09`) | Удаление / изменение окна доступности | **M2-B** |
| Получение уведомления (`REQ-M2-12`) | Пометка «прочитано» / «прочитать все» | **M2-C** |

### Out of Scope (низкий ROI для хакатона — осознанно НЕ делаем)

- **Полноценная система аккаунтов** (регистрация с паролем, подтверждение email, сброс пароля, удаление аккаунта с GDPR-процедурами): усложнит проверку менторами и демо, а ценности жюри не добавит.
- **Внешние каналы уведомлений** (SMTP/email, Telegram-боты, SMS): требуют ключей и интернета, рискованны на живом демо; заменяются офлайн in-app уведомлениями в SQLite.
- **Внешние СУБД и ORM** (PostgreSQL, Redis, SQLAlchemy, Alembic): нарушают требование запуска одной командой без Docker/сервисов.

---

## 6. Нефункциональные требования и инварианты

1. **Безопасность PII (серверный уровень):** ключ `pii` (`email`, `all_emails`, `phone`, `age`) включается **исключительно** для `role == "organizer"` на существующих и всех новых эндпоинтах. В `public`, `volunteer`, `coordinator`, QR-кодах и уведомлениях PII отсутствует. Поиск при `include_pii_in_search=False` не обращается к PII-колонкам в SQL.
2. **Офлайн и ноль внешних сервисов:** Python 3.10+ stdlib `sqlite3`, без платных API и обязательного интернета.
3. **Запуск одной командой:** `python3 start.py` (Linux/macOS) и `python start.py` (Windows) автоматически настраивают окружение и поднимают backend + frontend.
4. **Windows file-lock safety:** соединения `SQLiteRepository` корректно закрываются (`close()` / context manager); `pytest` никогда не пишет в `backend/data/event.db`.
5. **Мобильный UX:** интерактивные цели `>= 44px`, отсутствие горизонтального скролла на 360–430px, ошибки в формате `{ "error": { "code", "message", "details" } }` показываются простым языком.
6. **Аддитивность контракта и регрессионный пол:** при каждом PR все существующие backend-тесты (`pytest -v`), `npx tsc --noEmit` и `npm run build` остаются зелёными; при добавлении эндпоинтов обновляется [api-contract.md](./api-contract.md).

---

## 7. Рекомендуемый цикл веток и PR

| Волна | Рекомендуемая ветка | Состав | Изменяет `/api/v1`? |
| --- | --- | --- | --- |
| 1 | `feat/frontend` (синхронизировать с `main`) | `REQ-M1-FE-01`..`05`: полный UI поверх замороженных 15 эндпоинтов | Нет |
| 2 | `feat/m2-organizer-crud-export` | `REQ-M2-01`..`05`: CRUD смен/волонтёров, очистка ивента, статистика, экспорт CSV, вход реального волонтёра | Да (аддитивно) |
| 3 | `feat/m2-volunteer-selfservice-swap` | `REQ-M2-06`..`10`: Quick Swap, самозапись/отказ, обновление доступности, walk-in заявка | Да (аддитивно) |
| 4 | `feat/m2-qr-notifications` | `REQ-M2-11`..`12`: офлайн QR Check-in и in-app уведомления в SQLite | Да (аддитивно) |

**Правило процесса:** 1 PR = 1 законченный инкремент с проверками (pytest + tsc + build + ручной сценарий). Новые эндпоинты сначала фиксируются в [api-contract.md](./api-contract.md), затем реализуются в BE/FE.
