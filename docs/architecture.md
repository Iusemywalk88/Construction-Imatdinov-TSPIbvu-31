# Архитектура: «Онлайн-курсы с проверкой заданий»

Документ отвечает на два вопроса: из чего состоит система снаружи (C4) и как устроено её
ядро (UML). Все диаграммы — Mermaid, поэтому они живут в репозитории рядом с кодом и
проверяются на каждом коммите вместе с ним.

## Контекст системы (C4, уровень 1)

Кто пользуется системой и с какими внешними системами она связана.

```mermaid
C4Context
    title Онлайн-курсы: контекст
    Person(student, "Студент", "Записывается на курс")
    Person(teacher, "Преподаватель", "Создаёт курс")
    Person(admin, "Администратор", "Управляет ролями")
    System(platform, "Онлайн-курсы", "Курсы, задания, оценки")
    System_Ext(mail, "Почтовый сервис", "SMTP")
    System_Ext(identity, "Корпоративный вход", "OIDC")
    Rel(student, platform, "Сдаёт решения", "HTTPS")
    Rel(teacher, platform, "Проверяет", "HTTPS")
    Rel(admin, platform, "Настраивает", "HTTPS")
    Rel(platform, mail, "Письма", "SMTP")
    Rel(platform, identity, "Вход", "OIDC")
    UpdateRelStyle(student, platform, $offsetX="-20", $offsetY="-10")
    UpdateRelStyle(teacher, platform, $offsetX="10")
    UpdateRelStyle(admin, platform, $offsetX="-20", $offsetY="-12")
    UpdateRelStyle(platform, mail, $offsetX="10")
    UpdateRelStyle(platform, identity, $offsetX="10")
    UpdateLayoutConfig($c4ShapeInRow="2", $c4BoundaryInRow="1")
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
        Container(api, "API", "Python 3.14, FastAPI", "REST и ошибки RFC 9457")
        ContainerDb(db, "База данных", "PostgreSQL 18", "Курсы, задания, решения")
    }
    Rel(student, api, "Сдаёт решения", "HTTPS")
    Rel(teacher, api, "Ведёт курс", "HTTPS")
    Rel(api, db, "SQL")
    UpdateRelStyle(student, api, $offsetY="-40")
    UpdateRelStyle(teacher, api, $offsetY="-40")
    UpdateRelStyle(api, db, $offsetY="-12")
    UpdateLayoutConfig($c4ShapeInRow="2", $c4BoundaryInRow="1")
```

Контейнеров два, и это осознанно: вся бизнес-логика живёт в одном процессе API, потому что
курс на 500 студентов не требует отдельного сервиса, а транзакция «выставить оценку и
записать историю» проще в одной базе. Почтовый сервис остался на диаграмме контекста: в
контейнеры он не входит, потому что мы лишь вызываем его через порт `Notifier`, а тесты
подменяют его реализацией в памяти.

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
    participant API as Маршрут API
    participant Service as SubmissionService
    participant Course as Курс и задание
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
        Component(routes, "Маршруты", "FastAPI Router", "Принимают схему и вызывают сервис")
        Component(problems, "Обработчики ошибок", "RFC 9457", "Отдают application/problem+json")
        Component(deps, "Composition root", "FastAPI Depends", "Собирают зависимости на запрос")
        Component(services, "Сервисы", "Python", "Сценарии курса и проверки")
        ComponentDb(repo, "Репозитории", "SQLAlchemy 2.x", "Реализуют порты поверх сессии")
        Component(domain, "Домен", "dataclasses", "Правила, значения, порты")
    }
    Rel(routes, problems, "Ошибки")
    Rel(routes, deps, "Просит сервис")
    Rel(deps, services, "Создаёт")
    Rel(deps, repo, "Отдаёт порт")
    Rel(services, domain, "Правила")
    UpdateRelStyle(routes, problems, $offsetX="-20", $offsetY="-14")
    UpdateRelStyle(routes, deps, $offsetX="10")
    UpdateRelStyle(deps, services, $offsetX="-20", $offsetY="-14")
    UpdateRelStyle(deps, repo, $offsetX="10")
    UpdateRelStyle(services, domain, $offsetX="10")
    UpdateLayoutConfig($c4ShapeInRow="2", $c4BoundaryInRow="1")
```

Стрелки идут только внутрь: маршруты зависят от composition root и обработчиков ошибок,
сервисы — от домена, домен не знает ни о ком. `problems` — единственное место, где
доменная ошибка превращается в HTTP-ответ, поэтому формат ошибок одинаков для всех операций.

## Развёртывание

Где выполняется система: один процесс API и одна база, без кластера.

```mermaid
C4Deployment
    title Онлайн-курсы: развёртывание
    Deployment_Node(client, "Компьютер студента", "Windows, macOS, Linux") {
        Container(browser, "Браузер", "Chrome, Firefox", "Открывает /docs и страницы курса")
    }
    Deployment_Node(server, "Учебный сервер", "Ubuntu 24.04, 2 vCPU, 4 ГБ") {
        Container(api, "API", "Uvicorn", "Отдаёт REST и /docs")
        ContainerDb(db, "PostgreSQL 18", "База данных", "Хранит курсы и решения")
    }
    Rel(browser, api, "HTTPS")
    Rel(api, db, "SQL")
    UpdateLayoutConfig($c4ShapeInRow="2", $c4BoundaryInRow="1")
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
