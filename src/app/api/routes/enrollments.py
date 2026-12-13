from fastapi import APIRouter, status

from app.api.deps import CurrentUser, EnrollmentServiceDep
from app.api.params import (
    DEFAULT_OFFSET,
    DEFAULT_PAGE_SIZE,
    EnrollmentIdentifier,
    LimitQuery,
    OffsetQuery,
)
from app.api.schemas import EnrollmentCreate, EnrollmentPage, EnrollmentRead, enrollment_out
from app.domain.errors import ForbiddenError

router = APIRouter(prefix="/enrollments", tags=["enrollments"])


@router.post("", status_code=status.HTTP_201_CREATED, summary="Запись на курс")
def enroll(
    payload: EnrollmentCreate, actor: CurrentUser, service: EnrollmentServiceDep
) -> EnrollmentRead:
    return enrollment_out(service.enroll(actor, payload.course_id))


@router.get("", summary="Список записей")
def list_enrollments(
    actor: CurrentUser,
    service: EnrollmentServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_SIZE,
    offset: OffsetQuery = DEFAULT_OFFSET,
) -> EnrollmentPage:
    page = service.page(actor, limit=limit, offset=offset)
    return EnrollmentPage(
        items=[enrollment_out(item) for item in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/{enrollment_id}", summary="Запись по идентификатору")
def read_enrollment(
    enrollment_id: EnrollmentIdentifier,
    actor: CurrentUser,
    service: EnrollmentServiceDep,
) -> EnrollmentRead:
    enrollment = service.get(enrollment_id)
    if actor.is_student() and enrollment.student_id != actor.id:
        raise ForbiddenError("Студент видит только свои записи")
    return enrollment_out(enrollment)
