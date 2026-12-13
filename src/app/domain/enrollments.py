from dataclasses import dataclass
from datetime import datetime

from app.domain.errors import DomainError


@dataclass(frozen=True, slots=True)
class Enrollment:
    course_id: int
    student_id: int
    enrolled_at: datetime
    id: int | None = None

    def __post_init__(self) -> None:
        if self.course_id <= 0 or self.student_id <= 0:
            raise DomainError("Запись ссылается на несуществующие курс или студента")
        if self.enrolled_at.tzinfo is None:
            raise DomainError("Время записи должно быть с часовым поясом")

    @property
    def key(self) -> tuple[int, int]:
        return self.course_id, self.student_id
