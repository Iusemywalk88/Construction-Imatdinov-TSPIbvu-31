# API и база данных

Документ для ЛР4. Полная схема API — в [docs/api/openapi.json](api/openapi.json): её
выгружает `uv run python scripts/export_openapi.py`, а грейдер и Schemathesis сверяют файл
с тем, что отдаёт приложение.

## Модель данных

Семь таблиц: пользователи, курсы, уроки, задания, записи на курс, решения и проверки.
Связи и кардинальности — на диаграмме.

```mermaid
erDiagram
    USERS {
        int id PK
        string email UK
        string full_name
        string role
        string password_hash
        datetime created_at
    }
    COURSES {
        int id PK
        int teacher_id FK
        string title
        text description
        int capacity
        string status
        datetime published_at
        datetime created_at
    }
    LESSONS {
        int id PK
        int course_id FK
        string title
        int position
    }
    ASSIGNMENTS {
        int id PK
        int lesson_id FK
        string title
        datetime deadline
        int max_score
        int max_attempts
    }
    ENROLLMENTS {
        int id PK
        int course_id FK
        int student_id FK
        datetime enrolled_at
    }
    SUBMISSIONS {
        int id PK
        int course_id FK
        int assignment_id FK
        int student_id FK
        int attempt_no
        text content
        datetime submitted_at
        string status
        int score
        int max_score
        int penalty_percent
        int reviewer_id FK
        datetime reviewed_at
        text feedback
    }
    REVIEWS {
        int id PK
        int submission_id FK
        int reviewer_id FK
        int course_id FK
        int score
        text comment
        datetime created_at
    }
    USERS ||--o{ COURSES : "ведёт"
    USERS ||--o{ ENROLLMENTS : "записывается"
    COURSES ||--o{ ENROLLMENTS : "принимает"
    COURSES ||--o{ LESSONS : "состоит из"
    LESSONS ||--o| ASSIGNMENTS : "задаёт"
    ASSIGNMENTS ||--o{ SUBMISSIONS : "получает"
    USERS ||--o{ SUBMISSIONS : "отправляет"
    COURSES ||--o{ SUBMISSIONS : "собирает"
    SUBMISSIONS ||--o| REVIEWS : "проверяется"
```

## Нормализация

Схема приведена к третьей нормальной форме. В каждой таблице атомарные значения: нет
списков в столбцах, уроки и задания вынесены в отдельные таблицы, а не в JSON курса.
Частичных зависимостей нет, потому что все первичные ключи — суррогатные `id`, а не
составные. Транзитивных зависимостей тоже нет: `assignments` не хранит `course_id`,
он выводится через `lessons.course_id`; `submissions` не хранит `email` студента, только
`student_id`.

Сознательная денормализация одна: `submissions.course_id` дублирует связь
`assignments → lessons → courses`. Причина — курсорная пагинация решений по курсу:
запрос `WHERE course_id = ? AND id > ? ORDER BY id LIMIT ?` должен ходить по одному
индексу `(course_id, id)`, а не соединять три таблицы на каждой странице. Цена — риск
рассинхронизации: `course_id` заполняется один раз при создании решения из задания
и дальше не меняется, а перенос задания в другой курс в системе не предусмотрен. Проверка:
тест `test_course_submissions_use_cursor` и согласованность в `SubmissionService.submit`.

Ещё две осознанные денормализации поменьше: `submissions.max_score` и `penalty_percent`
хранят значения на момент отправки. Если преподаватель поменяет `max_score` задания позже,
в исторических решениях останется прежний максимум — это и нужно: оценка не должна
переписываться задним числом.

## Индексы и ограничения

| Объект | Где | Под какой запрос |
|--------|-----|------------------|
| `uq_users_email` | `users.email` | вход по email и проверка занятости адреса при регистрации |
| `ix_courses_teacher_status` | `courses(teacher_id, status)` | `GET /courses/mine`: курсы преподавателя с фильтром по статусу |
| `uq_lessons_course_position` | `lessons(course_id, position)` | порядок уроков в курсе и запрет двух уроков на одной позиции |
| `ix_enrollments_student_id` | `enrollments(student_id)` | `GET /enrollments` для студента |
| `uq_enrollments_course_student` | `enrollments(course_id, student_id)` | запрет повторной записи на курс (US-05) |
| `ix_submissions_course_id_id` | `submissions(course_id, id)` | курсорная пагинация решений курса |
| `ix_submissions_assignment_student` | `submissions(assignment_id, student_id)` | подсчёт попыток перед отправкой (US-08) |
| `uq_submissions_attempt` | `submissions(assignment_id, student_id, attempt_no)` | уникальность номера попытки |
| `ix_reviews_submission_id` | `reviews(submission_id)` | история проверок решения |
| `ck_users_role_allowed` | `users.role` | роль только из трёх значений |
| `ck_courses_status_allowed` | `courses.status` | статус только `draft`, `published`, `archived` |
| `ck_courses_capacity_positive` | `courses.capacity` | мест больше нуля |
| `ck_assignments_max_score_positive` | `assignments.max_score` | максимум больше нуля |
| `ck_assignments_max_attempts_positive` | `assignments.max_attempts` | лимит попыток больше нуля |
| `ck_submissions_status_allowed` | `submissions.status` | четыре состояния жизненного цикла |
| `ck_submissions_penalty_in_percent` | `submissions.penalty_percent` | штраф 0..100 |

Внешние ключи: `courses.teacher_id` (RESTRICT — преподавателя с курсами не удалить),
`lessons.course_id` и `assignments.lesson_id` (CASCADE — курс удаляется вместе с уроками),
`enrollments.*` (CASCADE), `submissions.reviewer_id` (SET NULL — ушедший проверяющий
не должен уносить решение), `reviews.submission_id` (CASCADE, UNIQUE — одно решение
проверяется один раз).

## Миграции

| Ревизия | Что делает | Как откатывается |
|---------|------------|------------------|
| `0001_create_users` | создаёт `users` с `CHECK` по роли и `UNIQUE` по email | `op.drop_table("users")` |
| `0002_create_courses_and_assignments` | создаёт `courses`, `lessons`, `assignments`, индекс `ix_courses_teacher_status` | удаляет три таблицы и индекс в обратном порядке |
| `0003_create_enrollments_and_reviews` | создаёт `enrollments`, `submissions`, `reviews` и четыре индекса | удаляет индексы, затем таблицы в порядке, обратном внешним ключам |

Проверка круга:

```
uv run alembic upgrade head
uv run alembic downgrade base      # таблиц не остаётся
uv run alembic upgrade head
uv run alembic check               # No new upgrade operations detected
```

Все типы переносимы между SQLite и PostgreSQL: `DateTime(timezone=True)`, явные длины
`String`, в `downgrade` нет `sa.DATETIME()`, который существует только в SQLite.
В CI грейдер прогоняет тот же круг на PostgreSQL 18, поэтому различия диалектов ловятся
до сдачи.

## Эндпоинты

| Метод | Путь | Что делает | Коды |
|-------|------|------------|------|
| POST | /auth/token | вход по email и паролю, выдаёт JWT на 15 минут | 200, 401, 422 |
| POST | /users | регистрация студента или преподавателя | 201, 409, 422 |
| GET | /users/me | профиль текущего пользователя | 200, 401 |
| GET | /users | список пользователей, только администратор | 200, 401, 403 |
| GET | /courses | опубликованные и черновики, пагинация offset | 200, 422 |
| GET | /courses/mine | курсы текущего преподавателя | 200, 401, 403 |
| POST | /courses | создание курса с уроками и заданиями | 201, 401, 403, 422 |
| GET | /courses/{course_id} | курс с уроками и заданиями | 200, 404 |
| POST | /courses/{course_id}/publish | публикация, требует хотя бы одно задание | 200, 401, 403, 409 |
| POST | /courses/{course_id}/archive | снятие с публикации | 200, 401, 403, 409 |
| GET | /courses/{course_id}/report | отчёт в text или csv | 200, 401, 403, 422 |
| GET | /courses/{course_id}/submissions | решения курса, пагинация курсором | 200, 401, 403 |
| POST | /enrollments | запись студента на курс | 201, 401, 403, 409 |
| GET | /enrollments | записи студента или все для преподавателя | 200, 401 |
| GET | /enrollments/{enrollment_id} | запись по идентификатору | 200, 401, 403, 404 |
| POST | /submissions | отправка решения | 201, 401, 403, 409, 422 |
| GET | /submissions | решения с фильтром по заданию | 200, 401, 422 |
| GET | /submissions/{submission_id} | решение по идентификатору | 200, 401, 403, 404 |
| POST | /submissions/{submission_id}/review | взять решение на проверку | 200, 401, 403, 409 |
| POST | /submissions/{submission_id}/grade | оценка 0..`max_score` | 200, 401, 403, 409, 422 |
| POST | /submissions/{submission_id}/return | возврат на доработку с комментарием | 200, 401, 403, 409, 422 |
| GET | /health | живость процесса и доступность базы | 200 |

21 операция над ресурсами плюс `/health`.

## Ошибки

Все ошибки — один формат RFC 9457: `Content-Type: application/problem+json` и поля `type`,
`title`, `status`, `detail`, `instance`. Формирует их единственное место —
`src/app/api/problems.py`.

| Исключение | Код | Когда |
|------------|-----|-------|
| `DomainError` | 422 | нарушено правило домена: пустое название, балл вне диапазона, просроченный дедлайн при политике отказа |
| `NotFoundError` | 404 | курса, задания, решения или пользователя нет |
| `ConflictError` | 409 | повторная запись, нет мест, лимит попыток, повторная публикация, дубликат email |
| `ForbiddenError` | 403 | чужой курс, студент пытается оценивать, чужое решение |
| `AuthenticationError` | 401 | нет токена, токен просрочен или подпись не сходится |
| `RequestValidationError` | 422 | тело или параметры не соответствуют схеме |
| `StarletteHTTPException` | 404, 405 | неизвестный путь или метод; заголовок `Allow` сохраняется |

`ProblemAwareFastAPI.openapi()` переписывает описания ответов: все 4xx и 5xx получают
`application/problem+json` со схемой `Problem`, к операциям с телом добавляется 400,
а к остальным — 401, 403, 404, 409 и 422. Так схема не расходится с поведением, иначе
Schemathesis падает на недокументированном коде (ST103) или content-type (ST105).
Внутренности наружу не уходят: `detail` — текст доменной ошибки, без имён таблиц
и трассировок.

## Пагинация

Списки принимают `limit` (1..100, по умолчанию 20) и `offset` (0..2^63−1) и отдают объект
`{"items": [...], "total": N, "limit": L, "offset": O}`. Голых массивов нет ни в одном
списке: их нельзя расширить, не сломав клиентов.

Для решений курса выбран курсор: `GET /courses/{course_id}/submissions?limit=20&cursor=123`.
Ответ — `{"items": [...], "next_cursor": 143, "limit": 20}`, где `next_cursor` — `id`
последнего элемента страницы. Почему курсор, а не offset: `OFFSET 100000` заставляет базу
прочитать и отбросить сто тысяч строк, а вставка нового решения сдвигает страницы, и клиент
видит дубликат или пропуск. Курсор идёт по индексу `ix_submissions_course_id_id`
и не зависит от вставок.

```
sqlite> EXPLAIN QUERY PLAN SELECT id FROM submissions
   ...> WHERE course_id = 1 AND id > 0 ORDER BY id LIMIT 21;
SEARCH submissions USING INDEX ix_submissions_course_id_id (course_id=? AND id>?)
```

Запрос с offset по той же таблице:

```
sqlite> EXPLAIN QUERY PLAN SELECT id FROM submissions
   ...> WHERE course_id = 1 ORDER BY id LIMIT 21 OFFSET 100000;
SEARCH submissions USING COVERING INDEX ix_submissions_course_id_id (course_id=?)
```

Индекс используется в обоих случаях, но во втором база всё равно проходит 100000 строк
индекса, а в первом читает ровно 21. На PostgreSQL 18 план будет `Index Only Scan using
ix_submissions_course_id_id`, и `EXPLAIN (ANALYZE)` в CI показывает разницу во времени
на больших объёмах; локально PostgreSQL не поднят, поэтому в документе — план SQLite.

Остальные списки оставлены на offset: у курсов и пользователей десятки записей, а
стабильный порядок (`ORDER BY id`) делает страницы детерминированными.

## Аутентификация и пароли

`POST /auth/token` проверяет пароль через `Argon2PasswordHasher` (Argon2id, `m=65536`,
`t=3`, `p=4`) и выдаёт JWT HS256 на 900 секунд. Зависимость `current_user` читает
`Authorization: Bearer`, проверяет подпись и срок и загружает пользователя из базы.
Хеш пароля не возвращается ни в одном ответе и не попадает в журнал: `UserRead` не содержит
этого поля, а `LoggingNotifier` пишет только идентификаторы.

Проверка ролей: студент не может оценивать (403), преподаватель видит только свои курсы
(`/courses/mine`). Администратор управляет курсом (`Course.require_teacher` его пропускает),
но решения не проверяет: `SubmissionService.start_review` и `decide` требуют
`Course.require_grader`, который допускает только преподавателя этого курса. Проверять
собственное решение нельзя никому — это отдельная проверка в `Submission.start_review`.

## Контрактное тестирование

`uv run pytest -m contract` пять раз подряд — каждый раз 22 операции и 50 примеров
на операцию, все прогоны зелёные:

```
run 1: 1 passed, 230 deselected, 22 subtests passed
run 2: 1 passed, 230 deselected, 22 subtests passed
run 3: 1 passed, 230 deselected, 22 subtests passed
run 4: 1 passed, 230 deselected, 22 subtests passed
run 5: 1 passed, 230 deselected, 22 subtests passed
```

Что нашёл Schemathesis и как исправлено:

- **ST204, 405 без заголовка `Allow`.** Первый прогон упал на `TRACE /auth/token`:
  обработчик `StarletteHTTPException` собирал новый `JSONResponse` и терял заголовки
  исключения, вместе с ними `Allow` из RFC 9110. Исправлено в `problems.problem_response`:
  заголовки исключения передаются в ответ, тест `test_unknown_method_keeps_allow_header`
  это фиксирует.
- **ST103, недокументированный 401.** `POST /auth/token` отвечает 401 при неверном пароле,
  а в схеме этого кода не было. Решено не точечной правкой, а общим правилом:
  `document_problems` добавляет 401, 403, 404, 409 и 422 каждой операции.
- **ST108, время без часового пояса.** SQLite возвращает наивный `datetime`, и ответ
  ломал формат `date-time`. Исправлено `as_utc` в репозитории: любое время читается
  как aware-datetime.

Остальные две проверки, отключённые в тесте шаблона (`allow_header_conformance`,
`positive_data_acceptance`), я не включал: первая конфликтует с маршрутизатором Starlette,
вторая запрещает API отвечать 4xx на данные, которые формально валидны, но нарушают
бизнес-правило (например, запись на неопубликованный курс).
