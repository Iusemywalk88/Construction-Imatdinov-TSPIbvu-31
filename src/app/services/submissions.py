from dataclasses import dataclass

from app.domain.courses import Assignment, Course
from app.domain.errors import ConflictError, DomainError, NotFoundError
from app.domain.penalties import LatePenaltyPolicy
from app.domain.ports import (
    Clock,
    CourseRepository,
    CursorPage,
    EnrollmentRepository,
    Notifier,
    Page,
    SubmissionRepository,
    UserRepository,
)
from app.domain.submissions import Submission, SubmissionStatus
from app.domain.users import User

GRADE_DECISION = "grade"
RETURN_DECISION = "return"


@dataclass(frozen=True, slots=True)
class ReviewDecision:
    decision: str
    score: int = 0
    comment: str = ""


class SubmissionService:
    def __init__(
        self,
        courses: CourseRepository,
        enrollments: EnrollmentRepository,
        submissions: SubmissionRepository,
        users: UserRepository,
        clock: Clock,
        penalty: LatePenaltyPolicy,
        notifier: Notifier,
    ) -> None:
        self._courses = courses
        self._enrollments = enrollments
        self._submissions = submissions
        self._users = users
        self._clock = clock
        self._penalty = penalty
        self._notifier = notifier

    def submit(self, actor: User, assignment_id: int, content: str) -> Submission:
        if actor.id is None:
            raise DomainError("Решение отправляет несохранённый пользователь")
        if not actor.is_student():
            raise ConflictError("Отправлять решения может только студент")
        assignment = self.require_assignment(assignment_id)
        course = self.require_course(assignment.course_id)
        if course.id is None:
            raise DomainError("Курс без идентификатора")
        if self._enrollments.find(course.id, actor.id) is None:
            raise ConflictError(f"Студент не записан на курс «{course.title}»")
        now = self._clock.now()
        plan = assignment.plan_attempt(
            at=now,
            attempts_used=self._submissions.count_attempts(assignment_id, actor.id),
            policy=self._penalty,
        )
        submission = Submission(
            assignment_id=assignment_id,
            student_id=actor.id,
            attempt_no=plan.attempt_no,
            content=content,
            submitted_at=now,
            penalty_percent=plan.penalty_percent,
            max_score=assignment.max_score,
            course_id=course.id,
        )
        stored = self._submissions.add(submission)
        self._notifier.submission_received(stored, actor, course.title)
        return stored

    def start_review(self, actor: User, submission_id: int) -> Submission:
        submission = self.get(submission_id)
        course = self.require_course(submission.course_id)
        course.require_teacher(actor)
        submission.start_review(actor)
        return self._submissions.save(submission)

    def decide(self, reviewer: User, submission_id: int, decision: ReviewDecision) -> Submission:
        submission = self.get(submission_id)
        course = self.require_course(submission.course_id)
        course.require_teacher(reviewer)
        now = self._clock.now()
        if decision.decision == GRADE_DECISION:
            assignment = self.require_assignment(submission.assignment_id)
            submission.grade(decision.score, assignment.max_score, reviewer, now)
        elif decision.decision == RETURN_DECISION:
            submission.return_for_revision(decision.comment, reviewer, now)
        else:
            raise DomainError(f"Неизвестное решение проверяющего: {decision.decision}")
        stored = self._submissions.save(submission)
        student = self.require_student(stored.student_id)
        if stored.status is SubmissionStatus.GRADED:
            self._notifier.submission_graded(stored, student, course.title)
        else:
            self._notifier.submission_returned(stored, student, course.title)
        return stored

    def get(self, submission_id: int) -> Submission:
        submission = self._submissions.get(submission_id)
        if submission is None:
            raise NotFoundError(f"Решение {submission_id} не найдено")
        return submission

    def page(
        self,
        actor: User,
        *,
        limit: int,
        offset: int,
        assignment_id: int | None = None,
    ) -> Page[Submission]:
        student_id = actor.id if actor.is_student() else None
        return self._submissions.page(
            limit=limit, offset=offset, assignment_id=assignment_id, student_id=student_id
        )

    def page_for_course(
        self, actor: User, course_id: int, *, limit: int, after_id: int | None
    ) -> CursorPage[Submission]:
        course = self.require_course(course_id)
        course.require_teacher(actor)
        return self._submissions.page_by_course(course_id, limit=limit, after_id=after_id)

    def require_student(self, student_id: int) -> User:
        student = self._users.get(student_id)
        if student is None:
            raise NotFoundError(f"Студент {student_id} не найден")
        return student

    def require_assignment(self, assignment_id: int) -> Assignment:
        assignment = self._courses.find_assignment(assignment_id)
        if assignment is None:
            raise NotFoundError(f"Задание {assignment_id} не найдено")
        if assignment.course_id is None:
            raise DomainError("Задание не привязано к курсу")
        return assignment

    def require_course(self, course_id: int | None) -> Course:
        if course_id is None:
            raise DomainError("Решение не привязано к курсу")
        course = self._courses.get(course_id)
        if course is None:
            raise NotFoundError(f"Курс {course_id} не найден")
        return course
