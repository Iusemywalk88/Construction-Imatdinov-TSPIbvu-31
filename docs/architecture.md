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
