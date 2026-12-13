from fastapi import APIRouter, status

from app.api.deps import (
    CourseServiceDep,
    CurrentUser,
    ReportServiceDep,
    SubmissionServiceDep,
)
from app.api.params import (
    DEFAULT_CURSOR,
    DEFAULT_OFFSET,
    DEFAULT_PAGE_SIZE,
    DEFAULT_REPORT_FORMAT,
    CourseIdentifier,
    CursorQuery,
    LimitQuery,
    OffsetQuery,
    ReportFormatQuery,
)
from app.api.schemas import (
    CourseCreate,
    CoursePage,
    CourseRead,
    ReportResponse,
    SubmissionCursorPage,
    course_out,
    submission_out,
)
from app.domain.course_builder import AssignmentDraft, CourseDraft, LessonDraft
from app.domain.courses import Course
from app.domain.ports import Page

router = APIRouter(prefix="/courses", tags=["courses"])


def _draft(payload: CourseCreate, teacher_id: int) -> CourseDraft:
    lessons = []
    for lesson in payload.lessons:
        source = lesson.assignment
        assignment = None
        if source is not None:
            assignment = AssignmentDraft(
                title=source.title,
                deadline=source.deadline,
                max_score=source.max_score,
                max_attempts=source.max_attempts,
            )
        lessons.append(LessonDraft(title=lesson.title, assignment=assignment))
    return CourseDraft(
        title=payload.title,
        teacher_id=teacher_id,
        description=payload.description,
        capacity=payload.capacity,
        lessons=tuple(lessons),
    )


def _page(page: Page[Course]) -> CoursePage:
    return CoursePage(
        items=[course_out(course) for course in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("", summary="Список курсов")
def list_courses(
    service: CourseServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_SIZE,
    offset: OffsetQuery = DEFAULT_OFFSET,
) -> CoursePage:
    return _page(service.page(limit=limit, offset=offset))


@router.get("/mine", summary="Мои курсы")
def list_my_courses(
    actor: CurrentUser,
    service: CourseServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_SIZE,
    offset: OffsetQuery = DEFAULT_OFFSET,
) -> CoursePage:
    return _page(service.mine(actor, limit=limit, offset=offset))


@router.post("", status_code=status.HTTP_201_CREATED, summary="Создание курса")
def create_course(
    payload: CourseCreate, actor: CurrentUser, service: CourseServiceDep
) -> CourseRead:
    course = service.create(actor, _draft(payload, actor.id or 0))
    return course_out(course)


@router.get("/{course_id}", summary="Курс по идентификатору")
def read_course(course_id: CourseIdentifier, service: CourseServiceDep) -> CourseRead:
    return course_out(service.get(course_id))


@router.post("/{course_id}/publish", summary="Публикация курса")
def publish_course(
    course_id: CourseIdentifier, actor: CurrentUser, service: CourseServiceDep
) -> CourseRead:
    return course_out(service.publish(actor, course_id))


@router.post("/{course_id}/archive", summary="Снятие курса с публикации")
def archive_course(
    course_id: CourseIdentifier, actor: CurrentUser, service: CourseServiceDep
) -> CourseRead:
    return course_out(service.archive(actor, course_id))


@router.get("/{course_id}/report", summary="Отчёт по курсу")
def read_report(
    course_id: CourseIdentifier,
    actor: CurrentUser,
    service: ReportServiceDep,
    report_format: ReportFormatQuery = DEFAULT_REPORT_FORMAT,
) -> ReportResponse:
    content = service.course_report(actor, course_id, report_format)
    return ReportResponse(format=report_format, content=content)


@router.get("/{course_id}/submissions", summary="Решения курса с курсором")
def list_course_submissions(
    course_id: CourseIdentifier,
    actor: CurrentUser,
    service: SubmissionServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_SIZE,
    cursor: CursorQuery = DEFAULT_CURSOR,
) -> SubmissionCursorPage:
    page = service.page_for_course(actor, course_id, limit=limit, after_id=cursor)
    return SubmissionCursorPage(
        items=[submission_out(item) for item in page.items],
        next_cursor=page.next_cursor,
        limit=page.limit,
    )
