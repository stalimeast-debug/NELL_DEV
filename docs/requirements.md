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

### Волна 2A: M2-2A — Ручной CRUD, обратимость, очередь Action Required, живое покрытие и аналитика организатора

| ID | Требование | Ключевая ценность | Аддитивные эндпоинты (черновик) |
| --- | --- | --- | --- |
| `REQ-M2-01` | Ручной CRUD смен: создание, редактирование (`day`, время, `post`, `min/max`) и удаление одной смены без переимпорта CSV. При `PATCH` проверяются затронутые назначения (`409` со списком конфликтующих волонтёров и опцией снять + уведомить); если есть чекины (`checkin_status != pending`), смена времени/длительности запрещена без явного пересчёта часов. При удалении смены с чекинами — запрет/предупреждение или архивирование (`archived`) вместо каскадного `DELETE` | Реальная работа на ивенте (12 б. Jury) и целостность инвариантов | `POST /api/v1/shifts`, `PATCH /api/v1/shifts/{id}`, `DELETE /api/v1/shifts/{id}` |
| `REQ-M2-02` | Ручной CRUD волонтёров: добавление, редактирование доступности/поста/заметок/PII (только `organizer`), ручное слияние двух карточек (с переносом назначений) для исправления недосклеек, удаление (при наличии чекинов — запрет/предупреждение или `archived`/`withdrawn`). Бейдж несовершеннолетних **`< 18`** отображается **строго `organizer`** | Закрывает правки после формы, ручную дедупликацию и безопасность `< 18` на поздних/тяжёлых сменах | `POST /api/v1/volunteers`, `PATCH /api/v1/volunteers/{id}`, `DELETE /api/v1/volunteers/{id}`, `POST /api/v1/volunteers/merge` |
| `REQ-M2-03` | Безопасная очистка / сброс данных ивента для `organizer` с явным подтверждением (отдельно от dev-only `/dev/reset`) | Симметрия к импорту CSV; защита от случайного сброса | `POST /api/v1/event/reset` (`organizer`, флаг подтверждения) |
| `REQ-M2-04` | Дашборд статистики организатора (перегруз/простой волонтёров, явка по постам, незакрытые смены) + экспорт табеля часов (`timesheet.csv` с контактами — **только `organizer`**) и расписания (`schedule.csv` — **строго без PII**) | **Originality (8 б.)** — *export*; удобство организатора | `GET /api/v1/stats/overview`, `GET /api/v1/export/timesheet.csv`, `GET /api/v1/export/schedule.csv` |
| `REQ-M2-05` | **Claimable Profile** — надёжная привязка / вход реального волонтёра после импорта `voluntari.csv` (без жёсткой зависимости от `v_001`): таблица `volunteers` является единственным источником идентичности (вход по email/phone или выбор профиля в демо-режиме; единое сообщение об ошибке без подсказки «такой email существует») | Устраняет риск `404`, разрыв `volunteers` vs `config.py` и перебор PII | Расширение `/api/v1/auth/login` (Claimable Profile по email/phone или выбор демо-профиля) |
| `REQ-M2-14` | **Очередь «Требуют внимания» (`Action Required`):** после импорта отдельная очередь для записей со статусами `unknown` / `empty` / `out_of_event`, где организатор в 2 клика вручную задаёт слоты доступности и возвращает волонтёров в пул `auto-assign` | Не даёт молча «потерять» 5–10 реальных волонтёров из-за нераспознанного текста | `GET /api/v1/volunteers?availability_status=unknown` (и `empty`/`out_of_event`) + `PATCH /api/v1/volunteers/{id}` |
| `REQ-M2-15` | **Фактическое покрытие на посту (`active_count`) и защита чекинов при `Auto-Assign`:** аддитивные поля живого покрытия (`active_count = assigned_count - absent_count`, `is_understaffed_live = active_count < min_volunteers`) без поломки M1-поля `coverage_status`; предупреждение «Нехватка на посту / нужна замена» + кнопка Quick Swap. При `auto-assign (reset_existing=true)` назначения с `checkin_status != pending` замораживаются (или требуют явного подтверждения) | Закрывает «ложно-зелёное» покрытие при `absent` и случайное затирание чекинов | Расширение ответа `GET /api/v1/shifts` и `GET /api/v1/public/schedule` (опциональные поля); guard в `POST /api/v1/shifts/auto-assign` |

### Волна 2B: M2-2B — Двухшаговый импорт CSV (`replace` / `merge`, `Preview → Resolve`)

Выделена в отдельный PR, чтобы самый объёмный по состоянию preview и UI блок не задерживал более быстрые и высокобалльные фичи Волны 2A.

| ID | Требование | Ключевая ценность | Аддитивные эндпоинты (черновик) |
| --- | --- | --- | --- |
| `REQ-M2-13` | **Режимы импорта CSV (`replace` / `merge`) с шагом `Preview → Resolve` и контролем автодедупликации:** `replace` по умолчанию (обратная совместимость с M1) + `merge` для доимпорта поверх живой БД. На шаге preview по каждому конфликту (`email`/`phone` или `shift_id`) организатор выбирает: `Пропустить`, `Обновить поля`, `Объединить заметки/контакты` или `Создать как нового` (семейный телефон), а также видит список слитых групп с отменой ложной автосклейки. Между `preview` и `apply` передаётся краткоживущий `preview_id` (либо повторно отправляется CSV вместе с картой `resolutions`); при `apply` конфликты **перепроверяются атомарно под `RLock`** — если за время просмотра в БД появились новые чекины или walk-in заявки, сервер возвращает `409` и обновлённый preview | Исключает тихую перезапись ручных правок, ошибки автодедупликации и применение устаревшего preview | `POST /api/v1/import/shifts/preview`, `POST /api/v1/import/shifts/apply`, `POST /api/v1/import/volunteers/preview`, `POST /api/v1/import/volunteers/apply` |

### Волна 3: M2-B — Двустороннее взаимодействие Организатор ↔ Волонтёр и Quick Swap

| ID | Требование | Ключевая ценность | Аддитивные эндпоинты (черновик) |
| --- | --- | --- | --- |
| `REQ-M2-06` | **Quick Swap (быстрая замена в 1 клик) + минимальный журнал `event_log`:** атомарная замена волонтёра A на подходящего кандидата B прямо из смены или сразу после отметки `absent`. Для `coordinator` подбор идёт через отдельный маршрут `GET /api/v1/shifts/{id}/swap-candidates` (**строго без `pii`**, исходный контракт `GET /api/v1/shifts/{id}/candidates` остаётся без изменений). Операция выполняется в **одной SQLite-транзакции под `RLock`**; в этой же волне вводится минимальная таблица `event_log`, куда фиксируются `absent`, swap и drop-события (слот в `assignments` чисто переходит к B) | **Originality (8 б.)** — *quick swaps*; **Ease of use (12 б.)**; сохраняет историю неявок без блокировки на Волну 4 | `GET /api/v1/shifts/{id}/swap-candidates` (`organizer`/`coordinator`, без PII), `POST /api/v1/shifts/{id}/swap` (`{ out_volunteer_id, in_volunteer_id }`, `organizer`/`coordinator`, без PII) |
| `REQ-M2-07` | Самозапись волонтёра на открытые (`uncovered`) смены с серверной проверкой доступности, перекрытий и `max_volunteers` **в одной SQLite-транзакции под `RLock`** (защита от гонки TOCTOU за последнее место; проигравший получает `409 SHIFT_FULL` и автообновление списка) | Двусторонняя модель вместо read-only; защита от гонок | `GET /api/v1/volunteer/open-shifts`, `POST /api/v1/volunteer/shifts/{id}/signup` |
| `REQ-M2-08` | Отказ волонтёра от назначенной смены / запрос замены (с причиной и предупреждением организатору). **Запрещено** для смен с `checkin_status != pending` (`409`) | Обратное действие к самозаписи и назначению без потери отработанных часов | `POST /api/v1/volunteer/shifts/{id}/drop` |
| `REQ-M2-09` | Обновление волонтёром своей доступности (добавление/изменение/удаление окон времени). **Запрещено** удаление/сужение слота, покрывающего активную смену (`409`), с предложением сначала отказаться от смены | Закрывает кейс «освободилось окно в воскресенье» без нарушения инвариантов | `PUT /api/v1/volunteer/me/availability` |
| `REQ-M2-10` | Лёгкая саморегистрация нового волонтёра (walk-in форма) + отзыв заявки. Перед созданием проверяется совпадение `email`/`phone` (**Claimable Profile** — привязка к существующей записи вместо дубля); отзыв заявки запрещён при наличии чекинов (`409`) | Закрывает кейс «новый волонтёр пришёл в день ивента» без плодения дублей | `POST /api/v1/volunteers/apply`, `DELETE /api/v1/volunteer/me/application` |

### Волна 4: M2-C — Офлайн-экстра для жюри

| ID | Требование | Ключевая ценность | Аддитивные эндпоинты (черновик) |
| --- | --- | --- | --- |
| `REQ-M2-11` | **Офлайн QR Check-in:** QR-бейдж в кабинете волонтёра кодирует **только `volunteer_id` / непрозрачный токен** (никогда `email`/`phone`/`age`) + сканер/ввод кода координатором | **Originality (8 б.)** — *QR check-in*; ноль утечки PII в QR | `POST /api/v1/checkin/qr` (или резолв через существующий `PUT .../checkin`) |
| `REQ-M2-12` | **Офлайн In-App уведомления и лента событий (SQLite):** строятся **поверх минимальной таблицы `event_log`**, созданной в Волне 3 (`REQ-M2-06`) — добавляются пользовательский UI-колокольчик в `AppShell`, счётчики непрочитанного и чтение ленты `GET /api/v1/events/log` (**строго без PII** в текстах уведомлений) | **Originality (8 б.)** — *notifications* + целостная история явки без внешних API | `GET /api/v1/notifications`, `POST /api/v1/notifications/{id}/read`, `POST /api/v1/notifications/read-all`, `GET /api/v1/events/log` |

---

## 5. Матрица обратимости действий (Action ↔ Reverse Action)

| Прямое действие | Обратное / парное действие | Статус |
| --- | --- | --- |
| `POST /auth/login` (вход) | `POST /auth/logout` (выход, отзыв токена) | **M1** |
| `POST /import/shifts` (импорт смен) | Редактирование/удаление смены (`REQ-M2-01`), очистка ивента (`REQ-M2-03`) | **M2-2A** *(в M1 только dev `/dev/reset`)* |
| `POST /import/volunteers` (импорт волонтёров) | Редактирование/удаление волонтёра (`REQ-M2-02`), очистка ивента (`REQ-M2-03`) | **M2-2A** *(в M1 только dev `/dev/reset`)* |
| `POST /shifts/auto-assign` (автораспределение) | Повторный запуск с `reset_existing: true` + ручное снятие | **M1 (BE)** / **M1-FE** |
| `POST /shifts/{id}/assignments` (ручное назначение) | `DELETE /shifts/{id}/assignments/{vol_id}` (снятие) | **M1 (BE)** / **M1-FE** |
| `POST /shifts/{id}/assignments` (назначение A) | Quick Swap `A → B` (`REQ-M2-06`) | **M2-B** |
| `PUT .../checkin` (`present` / `late` / `absent`) | Повторный `PUT .../checkin` со статусом `pending` (сброс отметки и часов) | **M1 (BE)** / **M1-FE** |
| Самозапись волонтёра на открытую смену (`REQ-M2-07`) | Отказ волонтёра от смены / запрос замены (`REQ-M2-08`) | **M2-B** |
| Walk-in заявка нового волонтёра (`REQ-M2-10`) | Отзыв заявки волонтёром / удаление организатором | **M2-B** |
| Добавление окна доступности (`REQ-M2-09`) | Удаление / изменение окна доступности | **M2-B** |
| Получение уведомления (`REQ-M2-12`) | Пометка «прочитано» / «прочитать все» | **M2-C** |
| Доимпорт CSV в режиме `merge` (`REQ-M2-13`) | `Preview → Resolve`: `Пропустить` / `Обновить` / `Объединить` / `Создать нового`, отмена ложной автосклейки | **M2-2B** |
| Ручное слияние двух волонтёров (`REQ-M2-02`) | Отмена ложной автосклейки на шаге `preview` (`REQ-M2-13`) | **M2-2A / M2-2B** |
| Разбор очереди `Action Required` (`REQ-M2-14`) | Изменение / очистка вручную заданных слотов доступности (`REQ-M2-02`) | **M2-2A** |
| Quick Swap `A → B` после `absent` (`REQ-M2-06`) | Обратный Swap `B → A`; история неявки A сохраняется в `event_log` (`REQ-M2-06` → feed в `REQ-M2-12`) | **M2-B** *(UI-лента: **M2-C**)* |

### Out of Scope и принятые границы области

- **Один активный ивент в БД (принятое ограничение):** текущая схема хранит дни недели (`mon..sun`) и время (`HH:MM`) без `event_id` и календарных дат. Для хакатона и одного мероприятия это осознанное упрощение — ветки M2 **не** переделывают схему под мульти-ивент.
- **Полноценная система аккаунтов** (регистрация с паролем, подтверждение email, сброс пароля, удаление аккаунта с GDPR-процедурами): усложнит проверку менторами и демо, а ценности жюри не добавит.
- **Внешние каналы уведомлений** (SMTP/email, Telegram-боты, SMS): требуют ключей и интернета, рискованны на живом демо; заменяются офлайн in-app уведомлениями в SQLite.
- **Внешние СУБД и ORM** (PostgreSQL, Redis, SQLAlchemy, Alembic): нарушают требование запуска одной командой без Docker/сервисов.

---

## 6. Нефункциональные требования и обязательные архитектурные инварианты M2

1. **Безопасность PII (серверный уровень):** ключ `pii` (`email`, `all_emails`, `phone`, `age`) включается **исключительно** для `role == "organizer"` на существующих и всех новых эндпоинтах. В `public`, `volunteer`, `coordinator`, QR-кодах и уведомлениях PII отсутствует. Поиск при `include_pii_in_search=False` не обращается к PII-колонкам в SQL.
2. **Офлайн и ноль внешних сервисов:** Python 3.10+ stdlib `sqlite3`, без платных API и обязательного интернета.
3. **Запуск одной командой:** `python3 start.py` (Linux/macOS) и `python start.py` (Windows) автоматически настраивают окружение и поднимают backend + frontend.
4. **Windows file-lock safety:** соединения `SQLiteRepository` корректно закрываются (`close()` / context manager); `pytest` никогда не пишет в `backend/data/event.db`.
5. **Мобильный UX:** интерактивные цели `>= 44px`, отсутствие горизонтального скролла на 360–430px, ошибки в формате `{ "error": { "code", "message", "details" } }` показываются простым языком.
6. **Аддитивность контракта и регрессионный пол:** при каждом PR все существующие backend-тесты (`pytest -v`), `npx tsc --noEmit` и `npm run build` остаются зелёными; при добавлении эндпоинтов обновляется [api-contract.md](./api-contract.md).

### Обязательные архитектурные инварианты M2 (системные стыки)

| Область | Инвариант | Механизм защиты |
| --- | --- | --- |
| **Идентичность (`Claimable Profile`)** | Таблица `volunteers` — единственный источник идентичности волонтёра (без разрыва с `config.py`). | Вход по email/phone или выбор демо-профиля; walk-in сначала ищет совпадение контактов, чтобы привязаться к существующей записи вместо дубля (`REQ-M2-05`, `REQ-M2-10`). |
| **Каскадная целостность при редактировании/удалении** | Нельзя тихо сломать доступность, пересечения или `worked_hours` существующих назначений. | `PATCH /shifts/{id}` проверяет затронутые назначения (`409` со списком конфликтующих и опцией снять + уведомить); при `checkin_status != pending` запрещена смена времени/длительности без явного пересчёта часов. Удаление слота доступности, покрывающего активную смену, возвращает `409`. Волонтёру запрещён `drop`/отзыв заявки после чекина; для организатора удаление сущностей с чекинами — запрет/предупреждение или `archived`/`withdrawn` (`REQ-M2-01`, `02`, `08`, `09`). |
| **Живое покрытие и защита чекинов** | `absent` не создаёт «ложно-зелёный» статус, `event_log` сохраняет историю неявок при Quick Swap, а `reset_existing=true` не стирает чекины. | Аддитивные поля `active_count = assigned_count - absent_count` и `is_understaffed_live` (не ломают M1 `coverage_status`); минимальная таблица `event_log` в SQLite вводится в **Волне 3** (`REQ-M2-06`) для фиксации `absent`/swap/drop, а в **Волне 4** (`REQ-M2-12`) поверх неё строятся уведомления и `GET /api/v1/events/log`; `auto-assign (reset_existing=true)` замораживает назначения с `checkin_status != pending` (или требует подтверждения) (`REQ-M2-15`). |
| **Конкурентность (TOCTOU) и свежесть UI** | Гонка за последнее место не превышает `max_volunteers`; телефон координатора не застревает на устаревшем списке; `apply` импорта не перезатирает свежие изменения. | Проверка `max_volunteers` + overlap + availability + запись `assignments` (и перепроверка конфликтов `Preview → Apply` в `REQ-M2-13`) выполняются **в одной SQLite-транзакции под `RLock`** (`409 SHIFT_FULL` / `409` с обновлённым preview). На `/checkin/:shiftId` и `/schedule` — лёгкий polling раз в 15–30 сек + кнопка «Обновить» + автоперечитка смены при `404`/`409`. |
| **Расширенный PII-барьер M2 и `< 18`** | Ни один новый M2-вектор не раскрывает `email`/`phone`/`age` неавторизованным ролям. | Отдельный маршрут `GET /api/v1/shifts/{id}/swap-candidates` для `coordinator` и `organizer` **строго без `pii`** (исходный `GET /api/v1/shifts/{id}/candidates` остаётся без изменений); QR кодирует только `volunteer_id` / непрозрачный токен; уведомления и `schedule.csv` без PII (`timesheet.csv` с контактами — только `organizer`); единая ошибка входа (защита от перебора email/phone); бейдж `< 18` виден **только `organizer`**. |
| **Граница области** | Один активный ивент в БД. | В ветках M2 не добавляются `event_id` и календарные даты поверх модели `mon..sun` + `HH:MM`. |

---

## 7. Рекомендуемый цикл веток и PR

| Волна | Рекомендуемая ветка | Состав | Изменяет `/api/v1`? |
| --- | --- | --- | --- |
| 1 | `feat/frontend` (синхронизировать с `main`) | `REQ-M1-FE-01`..`05`: полный UI поверх замороженных 15 эндпоинтов | Нет |
| 2A | `feat/m2-organizer-crud-export` | `REQ-M2-01`..`05`, `REQ-M2-14`, `REQ-M2-15`: CRUD смен/волонтёров с проверками конфликтов и ручным слиянием, бейдж `< 18`, очередь `Action Required`, `active_count` и заморозка чекинов при `reset_existing`, очистка ивента, статистика, экспорт CSV, Claimable Profile | Да (аддитивно) |
| 2B | `feat/m2-import-merge-preview` | `REQ-M2-13`: двухшаговый `merge` CSV (`Preview → Resolve`), `preview_id` / CSV + `resolutions`, перепроверка конфликтов под `RLock` при `apply` | Да (аддитивно) |
| 3 | `feat/m2-volunteer-selfservice-swap` | `REQ-M2-06`..`10`: Quick Swap (`swap-candidates` без PII + минимальная таблица `event_log` под `RLock`), самозапись/отказ (TOCTOU-safe, запрет drop после чекина), обновление доступности (защита активных слотов), walk-in заявка с дедупликацией контактов | Да (аддитивно) |
| 4 | `feat/m2-qr-notifications` | `REQ-M2-11`..`12`: офлайн QR Check-in (только ID/токен), in-app уведомления UI + счётчики непрочитанного и `GET /api/v1/events/log` поверх `event_log` из Волны 3 (без PII), polling 15–30 сек | Да (аддитивно) |

**Правило процесса:** 1 PR = 1 законченный инкремент с проверками (pytest + tsc + build + ручной сценарий). Новые эндпоинты сначала фиксируются в [api-contract.md](./api-contract.md), затем реализуются в BE/FE.
