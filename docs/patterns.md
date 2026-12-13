# Паттерны и принципы проектирования

Документ для ЛР2. Паттерны выбраны под задачи домена, а не наоборот: каждый закрывает
место, где без него пришлось бы править сущности при каждом новом требовании.

## Паттерны GoF

| Паттерн | Группа | Файл | Класс | Зачем |
|---------|--------|------|-------|-------|
| Builder | порождающий | src/app/domain/course_builder.py | CourseBuilder | курс собирается из названия, преподавателя, мест и уроков с заданиями, а build() проверяет обязательные части |
| Decorator | структурный | src/app/adapters/notifications.py | RetryingNotifier | повтор отправки письма оборачивает любой Notifier и не меняет сервисы, которые о нём ничего не знают |
| Strategy | поведенческий | src/app/domain/penalties.py | DailyPercentPenalty, NoPenalty, RejectLateSubmission | политика штрафа за просрочку заменяется без правки Assignment и SubmissionService |
| Strategy | поведенческий | src/app/domain/score_policy.py | WeightedScorePolicy, AverageScorePolicy | итоговый балл курса считается по весам или как среднее, и это тоже сменная политика |
| Observer | поведенческий | src/app/domain/events.py | SubmissionEventBus, NotificationObserver, AuditObserver | событие «решение отправлено, оценено, возвращено» рассылается подписчикам: письмо и аудит не знают друг о друге |

Все классы из таблицы существуют в указанных файлах и упоминаются в тестах:
`tests/unit/test_course_builder.py`, `tests/unit/test_notifications.py`,
`tests/unit/test_submissions.py` и `tests/unit/test_score_policy.py`, `tests/unit/test_events.py`.

## Builder

**Проблема.** Курс нельзя создать по частям: у него обязательны название и преподаватель,
а уроки с заданиями добавляются по одному. Конструктор `Course(title, teacher_id,
description, capacity, status, lessons, id, published_at)` на восемь позиций читается как
шифр, а забытое обязательное поле ловится только при публикации, когда данные уже
сохранены.

```mermaid
classDiagram
    class CourseBuilder {
        +titled(title) Self
        +described(description) Self
        +taught_by(teacher_id) Self
        +with_capacity(capacity) Self
        +with_lesson(draft) Self
        +build() Course
    }
    class CourseDraft {
        +str title
        +int teacher_id
        +tuple lessons
    }
    class LessonDraft {
        +str title
        +AssignmentDraft assignment
    }
    class Course {
        +str title
        +int teacher_id
        +list lessons
    }
    class Lesson
    class Assignment
    CourseBuilder ..> CourseDraft : принимает
    CourseBuilder ..> LessonDraft : принимает
    CourseBuilder ..> Course : собирает
    Course "1" *-- "*" Lesson : содержит
    Lesson "1" --> "0..1" Assignment : задаёт
```

**Почему Builder, а не альтернатива.** Фабричный метод дал бы один класс на каждый вид курса
(с заданиями, без заданий, архивный), но видов нет — есть один курс с переменным числом
частей. Телескопические конструкторы с перегрузками в Python не выразить. Словарь
аргументов потерял бы подсказки типов и проверку при `build()`.

**Что было бы без него.** Сборка курса размазалась бы по `CourseService.create` и схеме
Pydantic: проверка «нет названия» и «нет преподавателя» попала бы в маршрут, то есть в слой,
который должен только принять JSON. Тест на сборку без названия пришлось бы писать через
HTTP-клиент.

## Decorator

**Проблема.** US-14 требует письма после проверки, ADR-0003 — чтобы сбой почты не откатывал
оценку. Повторять отправку надо во всех четырёх методах `Notifier`, а сервисы не должны
обрастать циклами `for attempt in range(3)`.

```mermaid
classDiagram
    class Notifier {
        <<protocol>>
        +submission_received(submission, student, course_title) None
        +submission_graded(submission, student, course_title) None
        +submission_returned(submission, student, course_title) None
        +enrollment_created(enrollment, student, course_title) None
    }
    class RetryingNotifier {
        +_deliver(action: Callable) None
    }
    class RecordingNotifier
    class LoggingNotifier
    class BrokenNotifier
    Notifier <|.. RetryingNotifier : реализует
    Notifier <|.. RecordingNotifier : реализует
    Notifier <|.. LoggingNotifier : реализует
    RetryingNotifier --> Notifier : оборачивает
```

**Почему Decorator, а не альтернатива.** Наследование `RetryingRecordingNotifier`
заставило бы завести класс на каждое сочетание «реализация плюс повтор», то есть
комбинаторный взрыв. Аспект-ориентированный декоратор на уровне фреймворка закрыл бы
поведение, но сделал бы порядок вызовов неявным и недоступным в тестах без магии.
Декоратор из GoF держит обёртку явной: `RetryingNotifier(RecordingNotifier())`.

**Что было бы без него.** Цикл повторов попал бы в каждый метод сервиса или в один
`_send_mail` в `SubmissionService`, и тогда любой новый получатель письма (например, отчёт
деканату) копировал бы этот цикл. Тест «письмо уходит три раза при отказе почты» пришлось бы
писать через мок сервиса, а не через отдельный класс.

## Strategy: штраф за просрочку

**Проблема.** US-07 разрешает три политики: не штрафовать, снимать 10 процентов за сутки,
не принимать просроченное вовсе. Курс может выбрать любую, а `Assignment.plan_attempt`
должен посчитать номер попытки и процент, не зная, какая политика включена.

```mermaid
classDiagram
    class LatePenaltyPolicy {
        <<protocol>>
        +penalty_percent(late_by: timedelta) int
        +accepts_late() bool
    }
    class NoPenalty
    class DailyPercentPenalty {
        +int percent_per_day
    }
    class RejectLateSubmission
    class Assignment {
        +datetime deadline
        +plan_attempt(at, used, policy) AttemptPlan
    }
    class AttemptPlan {
        +int attempt_no
        +int penalty_percent
        +bool late
    }
    LatePenaltyPolicy <|.. NoPenalty
    LatePenaltyPolicy <|.. DailyPercentPenalty
    LatePenaltyPolicy <|.. RejectLateSubmission
    Assignment --> LatePenaltyPolicy : вызывает
    Assignment ..> AttemptPlan : возвращает
```

**Почему Strategy, а не альтернатива.** Цепочка `if policy == "penalty": ... elif
policy == "none"` внутри `plan_attempt` нарушает OCP: новая политика (например, «штраф
только за первое опоздание») потребовала бы правки сущности и её тестов. State не подходит:
политика не меняется в ходе жизни задания, это конфигурация курса. Таблица функций вместо
классов сломала бы проверку типов и лишила бы политику собственного состояния
(`percent_per_day`).

**Что было бы без него.** Проценты штрафа считались бы в `SubmissionService` рядом с
созданием решения, а `RejectLateSubmission` превратился бы в отдельную проверку
`if deadline_passed and not accepts_late` в двух местах: в сервисе и в тесте.

## Strategy: итоговый балл курса

**Проблема.** US-12 требует процент по весам максимумов, но деканат может попросить среднее
по работам. Формула живёт в одном месте, а способ расчёта — сменная политика.

```mermaid
classDiagram
    class CourseScorePolicy {
        <<protocol>>
        +overall(rows: Sequence~ScoreRow~) float
    }
    class WeightedScorePolicy
    class AverageScorePolicy
    class ScoreRow {
        +int score
        +int max_score
        +int penalty_percent
        +earned() int
        +percent() float
    }
    CourseScorePolicy <|.. WeightedScorePolicy
    CourseScorePolicy <|.. AverageScorePolicy
    WeightedScorePolicy --> ScoreRow : читает
```

**Почему Strategy, а не Template Method.** Template Method потребовал бы базового класса с
абстрактным шагом и наследниками, хотя общего кода между политиками почти нет: различаются
итоговая строка и делитель. Композиция оставляет каждую политику в четыре строки.

**Что было бы без него.** Формула `sum(score)/sum(max)` продублировалась бы в
`ReportService` и в отчёте, и при смене округления пришлось бы менять оба места — именно это
и было исправлено в ЛР3 приёмом Move Method.

## Observer

**Проблема.** После отправки и проверки решения нужно два независимых эффекта: письмо
студенту и запись в аудит. Сервис не должен знать ни про почту, ни про журнал.

```mermaid
classDiagram
    class SubmissionObserver {
        <<protocol>>
        +handle(event: SubmissionEvent) None
    }
    class SubmissionEventBus {
        +attach(observer) None
        +publish(event) None
        +submission_graded(submission, student, course_title) None
    }
    class NotificationObserver
    class AuditObserver {
        +list events
    }
    class SubmissionEvent {
        +SubmissionEventKind kind
        +User student
        +Submission submission
    }
    SubmissionObserver <|.. NotificationObserver
    SubmissionObserver <|.. AuditObserver
    SubmissionEventBus --> SubmissionObserver : уведомляет
    SubmissionEventBus ..> SubmissionEvent : создаёт
    NotificationObserver --> Notifier : вызывает
```

**Почему Observer, а не прямой вызов.** Прямые вызовы `notifier.submission_graded(...)` и
`audit.record(...)` в сервисе связали бы его с каждым новым подписчиком. Шина событий
оставляет одну точку расширения и позволяет в тесте подписать только `AuditObserver`.

**Что было бы без него.** `SubmissionService` знал бы про почту и аудит, а добавление
третьего эффекта (вебхук вуза) означало бы правку сервиса и всех его тестов.

## Принципы SOLID

| Принцип | Где (файл, класс) | Как соблюдается |
|---------|-------------------|-----------------|
| SRP | src/app/services/reports.py | сервис отчёта собирает строки и отдаёт их форматтеру, а расчёт итога — у политики; сам отчёт не пишет в базу |
| OCP | src/app/domain/penalties.py | новая политика штрафа — новый класс за протоколом LatePenaltyPolicy, Assignment и сервис не меняются |
| LSP | src/app/adapters/notifications.py | RetryingNotifier и RecordingNotifier взаимозаменяемы: оба принимают те же аргументы и не усиливают предусловия |
| ISP | src/app/domain/ports.py | порты разделены по назначению: CourseRepository не требует методов SubmissionRepository, Clock состоит из одного метода |
| DIP | src/app/services/submissions.py | SubmissionService зависит от протоколов CourseRepository, SubmissionRepository, Clock, Notifier, а не от SQLAlchemy и argon2 |

Честно о нарушениях, которые я оставил сознательно:

- В `src/app/services/submissions.py` метод `SubmissionService.decide` нарушает SRP и OCP:
  он разбирает строковый флаг `grade`/`return` и знает оба сценария проверки. Это осознанный
  запах для ЛР3: в задании ЛР3 нужно показать рефакторинг «Introduce Parameter Object»,
  и именно этот метод его демонстрирует.
- В `src/app/services/reports.py` функция `course_report` нарушает SRP: она и форматирует,
  и решает, что считать «просроченным». Запах Long Method и Switch Statements оставлен
  для ЛР3, где он разбирается двумя разными приёмами.
- В `src/app/services/enrollments.py` и `src/app/services/courses.py` продублирован поиск
  курса с выбрасыванием NotFoundError. Дублирование маленькое, но настоящее: исправляется
  в ЛР3 приёмом Extract Method, если понадобится общий помощник.
- `UserService.register` принимает email строкой и сам его нормализует. Это primitive
  obsession: значение Email появится в ЛР3 вместе с объектом-значением.

Список честный, а не декоративный: каждый пункт виден в коде и в журнале
[docs/refactoring.md](refactoring.md).
