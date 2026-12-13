import logging
import time
from collections.abc import Callable

from app.domain.enrollments import Enrollment
from app.domain.ports import Notifier
from app.domain.submissions import Submission
from app.domain.users import User

DELIVERY_ATTEMPTS = 3
RETRY_PAUSE_SECONDS = 0.05

logger = logging.getLogger("app.notifications")


class RecordingNotifier:
    def __init__(self) -> None:
        self.messages: list[str] = []

    def submission_received(self, submission: Submission, student: User, course_title: str) -> None:
        self.messages.append(
            f"решение {submission.id} принято от {student.email} по курсу {course_title}"
        )

    def submission_graded(self, submission: Submission, student: User, course_title: str) -> None:
        self.messages.append(
            f"решение {submission.id} оценено на {submission.score} для {student.email}"
        )

    def submission_returned(self, submission: Submission, student: User, course_title: str) -> None:
        self.messages.append(
            f"решение {submission.id} возвращено {student.email}: {submission.feedback}"
        )

    def enrollment_created(self, enrollment: Enrollment, student: User, course_title: str) -> None:
        self.messages.append(f"{student.email} записан на курс {course_title}")


class LoggingNotifier:
    def submission_received(self, submission: Submission, student: User, course_title: str) -> None:
        logger.info("submission %s received for course %s", submission.id, course_title)

    def submission_graded(self, submission: Submission, student: User, course_title: str) -> None:
        logger.info("submission %s graded for course %s", submission.id, course_title)

    def submission_returned(self, submission: Submission, student: User, course_title: str) -> None:
        logger.info("submission %s returned for course %s", submission.id, course_title)

    def enrollment_created(self, enrollment: Enrollment, student: User, course_title: str) -> None:
        logger.info("enrollment %s created for course %s", enrollment.id, course_title)


class RetryingNotifier:
    def __init__(self, inner: Notifier, attempts: int = DELIVERY_ATTEMPTS) -> None:
        self._inner = inner
        self._attempts = attempts

    def _deliver(self, action: Callable[[], None]) -> None:
        for attempt in range(1, self._attempts + 1):
            try:
                action()
                return
            except Exception as error:
                if attempt == self._attempts:
                    logger.warning("notification lost after %s attempts: %s", attempt, error)
                else:
                    time.sleep(RETRY_PAUSE_SECONDS)

    def submission_received(self, submission: Submission, student: User, course_title: str) -> None:
        self._deliver(lambda: self._inner.submission_received(submission, student, course_title))

    def submission_graded(self, submission: Submission, student: User, course_title: str) -> None:
        self._deliver(lambda: self._inner.submission_graded(submission, student, course_title))

    def submission_returned(self, submission: Submission, student: User, course_title: str) -> None:
        self._deliver(lambda: self._inner.submission_returned(submission, student, course_title))

    def enrollment_created(self, enrollment: Enrollment, student: User, course_title: str) -> None:
        self._deliver(lambda: self._inner.enrollment_created(enrollment, student, course_title))
