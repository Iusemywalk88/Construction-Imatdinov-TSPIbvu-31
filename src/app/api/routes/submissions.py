from fastapi import APIRouter, status

from app.api.deps import CurrentUser, SubmissionServiceDep
from app.api.params import (
    DEFAULT_ASSIGNMENT,
    DEFAULT_OFFSET,
    DEFAULT_PAGE_SIZE,
    AssignmentFilter,
    LimitQuery,
    OffsetQuery,
    SubmissionIdentifier,
)
from app.api.schemas import (
    GradeRequest,
    ReturnRequest,
    SubmissionCreate,
    SubmissionPage,
    SubmissionRead,
    submission_out,
)
from app.domain.errors import ForbiddenError
from app.services.submissions import GRADE_DECISION, RETURN_DECISION, ReviewDecision

router = APIRouter(prefix="/submissions", tags=["submissions"])


@router.post("", status_code=status.HTTP_201_CREATED, summary="Отправка решения")
def submit(
    payload: SubmissionCreate, actor: CurrentUser, service: SubmissionServiceDep
) -> SubmissionRead:
    submission = service.submit(actor, payload.assignment_id, payload.content)
    return submission_out(submission)


@router.get("", summary="Список решений")
def list_submissions(
    actor: CurrentUser,
    service: SubmissionServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_SIZE,
    offset: OffsetQuery = DEFAULT_OFFSET,
    assignment_id: AssignmentFilter = DEFAULT_ASSIGNMENT,
) -> SubmissionPage:
    page = service.page(actor, limit=limit, offset=offset, assignment_id=assignment_id)
    return SubmissionPage(
        items=[submission_out(item) for item in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/{submission_id}", summary="Решение по идентификатору")
def read_submission(
    submission_id: SubmissionIdentifier,
    actor: CurrentUser,
    service: SubmissionServiceDep,
) -> SubmissionRead:
    submission = service.get(submission_id)
    if actor.is_student() and submission.student_id != actor.id:
        raise ForbiddenError("Студент видит только свои решения")
    return submission_out(submission)


@router.post("/{submission_id}/review", summary="Взять решение на проверку")
def take_on_review(
    submission_id: SubmissionIdentifier,
    actor: CurrentUser,
    service: SubmissionServiceDep,
) -> SubmissionRead:
    return submission_out(service.start_review(actor, submission_id))


@router.post("/{submission_id}/grade", summary="Оценить решение")
def grade_submission(
    submission_id: SubmissionIdentifier,
    payload: GradeRequest,
    actor: CurrentUser,
    service: SubmissionServiceDep,
) -> SubmissionRead:
    decision = ReviewDecision(GRADE_DECISION, payload.score, payload.comment)
    return submission_out(service.decide(actor, submission_id, decision))


@router.post("/{submission_id}/return", summary="Вернуть решение на доработку")
def return_submission(
    submission_id: SubmissionIdentifier,
    payload: ReturnRequest,
    actor: CurrentUser,
    service: SubmissionServiceDep,
) -> SubmissionRead:
    decision = ReviewDecision(RETURN_DECISION, comment=payload.comment)
    return submission_out(service.decide(actor, submission_id, decision))
