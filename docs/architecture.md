# Архитектура: «Онлайн-курсы с проверкой заданий»

Документ отвечает на два вопроса: из чего состоит система снаружи (C4) и как устроено её
ядро (UML). Все диаграммы — Mermaid, поэтому они живут в репозитории рядом с кодом и
проверяются на каждом коммите вместе с ним.

## Контекст системы (C4, уровень 1)

Кто пользуется системой и с какими внешними системами она связана.

```mermaid
C4Context
    title Онлайн-курсы: контекст
    Person(student, "Студент", "Записывается на курс, отправляет решения, смотрит баллы")
    Person(teacher, "Преподаватель", "Собирает курс, проверяет решения, смотрит отчёт")
    Person(admin, "Администратор", "Заводит преподавателей и снимает курсы с публикации")
    System(platform, "Онлайн-курсы", "Курсы, задания, решения и оценки")
    System_Ext(mail, "Почтовый сервис", "Доставляет письма о записи и оценке")
    System_Ext(identity, "Корпоративный вход", "Подтверждает личность сотрудников")
    Rel(student, platform, "Записывается, отправляет решения", "HTTPS")
    Rel(teacher, platform, "Публикует курс, проверяет решения", "HTTPS")
    Rel(admin, platform, "Управляет ролями и статусами курсов", "HTTPS")
    Rel(platform, mail, "Отправляет уведомления", "SMTP")
    Rel(platform, identity, "Проверяет вход сотрудника", "OIDC")
```

Три человеческие роли различаются правами: студент не может оценивать, преподаватель видит
только свои курсы, администратор не выставляет оценки. Внешние системы вынесены за границу
системы, потому что мы не управляем их доступностью: письмо может не уйти, а вход через
корпоративный провайдер ещё не реализован и закрыт портом.

## Контейнеры (C4, уровень 2)

Что запускается и что хранит данные.

```mermaid
C4Container
    title Онлайн-курсы: контейнеры
    Person(student, "Студент", "Браузер")
    Person(teacher, "Преподаватель", "Браузер")
    System_Boundary(platform, "Онлайн-курсы") {
        Container(api, "API", "Python 3.14, FastAPI, Uvicorn", "REST поверх доменных сервисов, ошибки RFC 9457")
        ContainerDb(db, "База данных", "PostgreSQL 18, SQLite в тестах", "Пользователи, курсы, задания, записи, решения, оценки")
    }
    Container_Ext(mail, "Почтовый шлюз", "SMTP-релей", "Принимает письма и доставляет их")
    Rel(student, api, "Отправляет решения, читает баллы", "HTTPS, JSON")
    Rel(teacher, api, "Создаёт курсы, ставит оценки", "HTTPS, JSON")
    Rel(api, db, "Читает и пишет через SQLAlchemy 2.x", "SQL")
    Rel(api, mail, "Отправляет письма через порт Notifier", "SMTP")
```

Контейнеров два, и это осознанно: вся бизнес-логика живёт в одном процессе API, потому что
курс на 500 студентов не требует отдельного сервиса, а транзакция «выставить оценку и
записать историю» проще в одной базе. Почтовый шлюз вынесен наружу как `Container_Ext`:
он не наш, мы лишь вызываем его через порт `Notifier`, поэтому тесты подменяют его
реализацией в памяти.

## Диаграмма классов предметной области

Модель ядра: сущности с поведением, значения без идентичности и две взаимозаменяемые
политики.

```mermaid
classDiagram
    class User {
        +int id
        +Email email
        +Role role
        +str full_name
        +is_teacher() bool
        +is_student() bool
    }
    class Course {
        +int id
        +str title
        +CourseStatus status
        +int capacity
        +list~Lesson~ lessons
        +publish(now: datetime) None
        +enroll(student: User, enrolled: int, at: datetime) Enrollment
        +require_teacher(actor: User) None
    }
    class Lesson {
        +int id
        +str title
        +int position
        +Assignment assignment
    }
    class Assignment {
        +int id
        +datetime deadline
        +int max_score
        +int max_attempts
        +plan_attempt(at: datetime, used: int, policy: LatePenaltyPolicy) AttemptPlan
    }
    class Enrollment {
        +int id
        +int course_id
        +int student_id
        +datetime enrolled_at
    }
    class Submission {
        +int id
        +int attempt_no
        +SubmissionStatus status
        +int penalty_percent
        +start_review(reviewer: User) None
        +grade(score: Score, reviewer: User, at: datetime) None
        +return_for_revision(feedback: str, at: datetime) None
    }
    class Review {
        +int id
        +int submission_id
        +int reviewer_id
        +Score score
        +datetime created_at
    }
    class LatePenaltyPolicy {
        <<protocol>>
        +penalty_percent(late_by: timedelta) int
        +accepts_late() bool
    }
    class CourseScorePolicy {
        <<protocol>>
        +overall(rows: Sequence~ScoreRow~) float
    }
    User "1" --> "*" Enrollment : записывается
    Course "1" *-- "*" Lesson : содержит
    Lesson "1" --> "0..1" Assignment : задаёт
    User "1" --> "*" Submission : отправляет
    Submission "1" --> "0..1" Review : получает
    Submission "*" --> "1" Assignment : относится к
    LatePenaltyPolicy <|.. DailyPercentPenalty
    CourseScorePolicy <|.. WeightedScorePolicy
```

Поведение вынесено в сущности, а не в сервисы: `Course.enroll` сам проверяет статус, места
и повторную запись, `Assignment.plan_attempt` считает номер попытки и штраф, `Submission`
знает свой жизненный цикл. Политики — отдельные классы за протоколами, поэтому новый способ
штрафа не требует правки сущностей.

## Диаграмма последовательности: отправка решения (US-06, US-07, US-08)

Ключевой сценарий целиком, включая ветку отказа: на нём видно, где проверяется каждый
критерий приёмки.

```mermaid
sequenceDiagram
    autonumber
    actor Student as Студент
    participant API as Маршрут POST /submissions
    participant Service as SubmissionService
    participant Course as Course и Assignment
    participant Repo as SubmissionRepository
    participant Outbox as Notifier
    Student->>API: решение и идентификатор задания
    API->>Service: submit(actor, assignment_id, content)
    Service->>Course: найти курс по заданию
    alt студент не записан или дедлайн прошёл без права сдачи
        Course-->>Service: ConflictError или DomainError
        Service-->>API: ошибка домена
        API-->>Student: 409 или 422 в формате application/problem+json
    else запись есть, попытка свободна
        Course-->>Service: AttemptPlan(номер попытки, штраф)
        Service->>Repo: add(Submission)
        Repo-->>Service: сохранённое решение с идентификатором
        Service->>Outbox: submission_received(решение, студент)
        Service-->>API: решение
        API-->>Student: 201 и карточка решения
    end
```

Проверки из критериев приёмки стоят в конкретных местах: «записан ли студент» и «истёк ли
дедлайн» — в `Course.enroll`/`Assignment.plan_attempt` (шаг 3–4), «лимит попыток» — в
`Assignment.plan_attempt`, «отказ без сохранения» — потому что `Repo.add` вызывается только
в ветке `else`. Ошибка уходит в обработчик `problems`, который и формирует
`application/problem+json`.

## Состояния решения

Жизненный цикл, который нельзя перескочить: из «оценено» назад пути нет.

```mermaid
stateDiagram-v2
    [*] --> Submitted : студент отправил попытку
    Submitted --> UnderReview : преподаватель взял на проверку
    UnderReview --> Graded : оценка 0..max_score
    UnderReview --> Returned : возврат с комментарием
    Returned --> Submitted : новая попытка, если лимит не исчерпан
    Graded --> [*]
```

Диаграмма состояний — источник правды для `Submission.start_review`, `grade` и
`return_for_revision`: каждый метод проверяет исходное состояние и бросает `ConflictError`
на недопустимом переходе. Возврат из «оценено» запрещён, потому что оценка уже показана
студенту и попала в отчёт.

## Компоненты API-контейнера

Из чего состоит самый сложный контейнер изнутри: слои и правило зависимостей.

```mermaid
C4Component
    title Онлайн-курсы: компоненты API
    Container_Boundary(api, "API") {
        Component(routes, "Маршруты", "FastAPI Router", "Принимают схему, вызывают сервис, возвращают схему")
        Component(problems, "Обработчики ошибок", "RFC 9457", "Переводят доменные ошибки в application/problem+json")
        Component(deps, "Composition root", "FastAPI Depends", "Собирают сервисы и сессию на запрос")
        Component(services, "Сервисы", "Python", "Сценарии: запись, отправка решения, проверка, отчёт")
        Component(domain, "Домен", "dataclasses", "Сущности, значения, политики, порты")
        ComponentDb(repo, "Репозитории", "SQLAlchemy 2.x", "Реализуют порты поверх сессии")
    }
    Rel(routes, deps, "Просит готовый сервис")
    Rel(routes, problems, "Отдаёт исключение")
    Rel(deps, services, "Создаёт с зависимостями")
    Rel(services, domain, "Вызывает правила")
    Rel(deps, repo, "Передаёт как реализацию порта")
```

Стрелки идут только внутрь: маршруты знают сервисы, сервисы знают порты домена, домен
не знает ни о ком. `problems` — единственное место, где доменная ошибка превращается в
HTTP-ответ, поэтому формат ошибок одинаков для всех операций.

## Развёртывание

Где выполняется система: один процесс API и одна база, без кластера.

```mermaid
C4Deployment
    title Онлайн-курсы: развёртывание
    Deployment_Node(client, "Компьютер студента", "Windows, macOS, Linux") {
        Container(browser, "Браузер", "Chrome, Firefox", "Открывает документацию API и страницы курса")
    }
    Deployment_Node(server, "Учебный сервер", "Ubuntu 24.04, 2 vCPU, 4 ГБ") {
        Container(api, "API", "Uvicorn, 1 процесс", "Отдаёт REST и документацию /docs")
        Deployment_NodeDb(volume, "Дисковый том", "ext4, 20 ГБ") {
            ContainerDb(db, "PostgreSQL 18", "База данных", "Хранит курсы, решения, оценки")
        }
    }
    Rel(browser, api, "HTTPS")
    Rel(api, db, "TCP 5432")
```

В учебном развёртывании один процесс Uvicorn: нагрузка курса — десятки студентов, поэтому
горизонтальное масштабирование не окупается, а вертикальное упирается в базу. В CI тот же
код поднимается на SQLite, чтобы миграции и API проверялись без Docker.

## Архитектурный стиль

Модульный монолит: один процесс, внутри — жёсткие слои `domain → services → adapters/db/api`.
Зависимости направлены к домену, домен не импортирует FastAPI, SQLAlchemy и Pydantic, что
проверяет отдельная проверка грейдера и контракт `import-linter`. Такой стиль выбран потому,
что все сценарии курса укладываются в одну транзакцию и одну базу: отдельный сервис
уведомлений дал бы сетевую ошибку там, где сейчас достаточно повторной попытки в
`RetryingNotifier`. Подробности и отвергнутые альтернативы — в ADR.

## Решения

- [0001 — модульный монолит](adr/0001-modular-monolith.md)
- [0002 — SQLite для тестов, PostgreSQL в эксплуатации](adr/0002-sqlite-tests-postgres-runtime.md)
- [0003 — синхронный порт уведомлений с повтором](adr/0003-synchronous-notifications.md)
- [0004 — время в UTC, баллы целыми числами](adr/0004-utc-time-and-integer-scores.md)
