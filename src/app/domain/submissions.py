from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from app.domain.errors import ConflictError, DomainError, ForbiddenError
from app.domain.score_policy import ScoreRow
from app.domain.users import User

CONTENT_MAX_LENGTH = 20_000
FEEDBACK_MAX_LENGTH = 2_000
REVIEW_SLA_HOURS = 72


class SubmissionStatus(StrEnum):
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    GRADED = "graded"
    RETURNED = "returned"


@dataclass(slots=True)
class Submission:
    assignment_id: int
    student_id: int
    attempt_no: int
    content: str
    submitted_at: datetime
    status: SubmissionStatus = SubmissionStatus.SUBMITTED
    penalty_percent: int = 0
    score: int | None = None
    max_score: int | None = None
    reviewer_id: int | None = None
    reviewed_at: datetime | None = None
    feedback: str = ""
    course_id: int | None = None
    id: int | None = None

    def __post_init__(self) -> None:
        content = self.content.strip()
        if not content:
            raise DomainError("Решение не может быть пустым")
        if len(content) > CONTENT_MAX_LENGTH:
            raise DomainError(f"Решение длиннее {CONTENT_MAX_LENGTH} символов")
        self.content = content
        if self.submitted_at.tzinfo is None:
            raise DomainError("Время отправки должно быть с часовым поясом")
        if self.attempt_no < 1:
            raise DomainError("Номер попытки начинается с единицы")
        if not 0 <= self.penalty_percent <= 100:
            raise DomainError("Штраф должен быть от 0 до 100 процентов")

    def start_review(self, reviewer: User) -> None:
        if self.status is not SubmissionStatus.SUBMITTED:
            raise ConflictError(
                f"Взять на проверку можно только отправленное решение, а оно {self.status}"
            )
        if reviewer.id is not None and reviewer.id == self.student_id:
            raise ForbiddenError("Студент не может проверять собственное решение")
        if reviewer.id is None:
            raise DomainError("Проверяющий должен быть сохранён")
        self.status = SubmissionStatus.UNDER_REVIEW
        self.reviewer_id = reviewer.id

    def grade(self, score: int, max_score: int, reviewer: User, at: datetime) -> None:
        if self.status is not SubmissionStatus.UNDER_REVIEW:
            raise ConflictError("Оценку можно выставить только решению на проверке")
        if not 0 <= score <= max_score:
            raise DomainError(f"Балл {score} вне диапазона 0..{max_score}")
        if reviewer.id is None:
            raise DomainError("Проверяющий должен быть сохранён")
        self.status = SubmissionStatus.GRADED
        self.score = score
        self.max_score = max_score
        self.reviewer_id = reviewer.id
        self.reviewed_at = at

    def return_for_revision(self, feedback: str, reviewer: User, at: datetime) -> None:
        if self.status is not SubmissionStatus.UNDER_REVIEW:
            raise ConflictError("Вернуть на доработку можно только решение на проверке")
        comment = feedback.strip()
        if not comment:
            raise DomainError("Возврат на доработку требует комментария")
        if len(comment) > FEEDBACK_MAX_LENGTH:
            raise DomainError(f"Комментарий длиннее {FEEDBACK_MAX_LENGTH} символов")
        if reviewer.id is None:
            raise DomainError("Проверяющий должен быть сохранён")
        self.status = SubmissionStatus.RETURNED
        self.feedback = comment
        self.reviewer_id = reviewer.id
        self.reviewed_at = at

    def final_score(self) -> int:
        if self.score is None or self.max_score is None:
            return 0
        return round(self.score * (100 - self.penalty_percent) / 100)

    def score_row(self) -> ScoreRow:
        return ScoreRow(
            student_id=self.student_id,
            score=self.score or 0,
            max_score=self.max_score or 0,
            penalty_percent=self.penalty_percent,
        )

    def is_graded(self) -> bool:
        return self.status is SubmissionStatus.GRADED


@dataclass(frozen=True, slots=True)
class Review:
    submission_id: int
    reviewer_id: int
    course_id: int
    score: int
    comment: str
    created_at: datetime
    id: int | None = None

    def __post_init__(self) -> None:
        if self.score < 0:
            raise DomainError("Оценка не может быть отрицательной")
        if self.created_at.tzinfo is None:
            raise DomainError("Время проверки должно быть с часовым поясом")
