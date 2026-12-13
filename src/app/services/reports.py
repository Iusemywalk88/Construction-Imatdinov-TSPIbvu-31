from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.domain.errors import DomainError, NotFoundError
from app.domain.ports import CourseRepository, SubmissionRepository, UserRepository
from app.domain.score_policy import CourseScorePolicy
from app.domain.users import User


@dataclass(frozen=True, slots=True)
class ReportLine:
    student: str
    attempts: int
    score: int
    max_score: int
    status: str
    penalty_percent: int


class ReportRenderer(Protocol):
    def render(self, lines: Sequence[ReportLine], overall: float) -> str: ...


class TextReportRenderer:
    def render(self, lines: Sequence[ReportLine], overall: float) -> str:
        if not lines:
            return "Онлайн-курсы: отчёт по курсу\nПока нет ни одного решения\n"
        header = "Онлайн-курсы: отчёт по курсу"
        rule = "-" * 60
        body = []
        best = lines[0]
        for line in lines:
            if line.max_score and line.score * 100 / line.max_score >= 60:
                verdict = "зачтено"
            else:
                verdict = "не зачтено"
            mark = "просрочено" if line.penalty_percent >= 30 else "в срок"
            body.append(
                f"{line.student:<24} попыток {line.attempts}, "
                f"балл {line.score}/{line.max_score}, {line.status}, {verdict}, {mark}"
            )
            if (
                line.max_score
                and best.max_score
                and line.score / line.max_score > best.score / best.max_score
            ):
                best = line
        summary = [
            f"Всего решений: {len(lines)}",
            f"Лучший результат: {best.student} ({best.score}/{best.max_score})",
            f"Итог курса: {round(overall, 1)} %",
        ]
        return "\n".join([header, rule, *body, rule, *summary]) + "\n"


class CsvReportRenderer:
    def render(self, lines: Sequence[ReportLine], overall: float) -> str:
        rows = ["student,attempts,score,max,status,penalty"]
        for line in lines:
            rows.append(
                f"{line.student},{line.attempts},{line.score},"
                f"{line.max_score},{line.status},{line.penalty_percent}"
            )
        rows.append(f"overall,{round(overall, 1)}")
        return "\n".join(rows) + "\n"


RENDERERS: dict[str, ReportRenderer] = {"text": TextReportRenderer(), "csv": CsvReportRenderer()}


def report_renderer(fmt: str) -> ReportRenderer:
    renderer = RENDERERS.get(fmt)
    if renderer is None:
        raise DomainError(f"Неизвестный формат отчёта: {fmt}")
    return renderer


def course_report(lines: Sequence[ReportLine], overall: float, fmt: str) -> str:
    return report_renderer(fmt).render(lines, overall)


class ReportService:
    def __init__(
        self,
        courses: CourseRepository,
        submissions: SubmissionRepository,
        users: UserRepository,
        scores: CourseScorePolicy,
    ) -> None:
        self._courses = courses
        self._submissions = submissions
        self._users = users
        self._scores = scores

    def course_report(self, actor: User, course_id: int, report_format: str) -> str:
        course = self._courses.get(course_id)
        if course is None:
            raise NotFoundError(f"Курс {course_id} не найден")
        course.require_teacher(actor)
        submissions = sorted(
            self._submissions.for_course(course_id),
            key=lambda submission: (submission.student_id, submission.attempt_no),
        )
        lines = []
        for submission in submissions:
            student = self._users.get(submission.student_id)
            name = student.full_name if student is not None else f"Студент {submission.student_id}"
            final = round((submission.score or 0) * (100 - submission.penalty_percent) / 100)
            lines.append(
                ReportLine(
                    student=name,
                    attempts=submission.attempt_no,
                    score=final,
                    max_score=submission.max_score or 0,
                    status=str(submission.status),
                    penalty_percent=submission.penalty_percent,
                )
            )
        overall = self._scores.overall([item.score_row() for item in submissions])
        return course_report(lines, overall, report_format)
