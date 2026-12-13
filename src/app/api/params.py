from typing import Annotated

from fastapi import Path, Query

from app.api.schemas import DEFAULT_LIMIT, MAX_IDENTIFIER, MAX_LIMIT, ReportFormat

DEFAULT_PAGE_SIZE = DEFAULT_LIMIT
DEFAULT_OFFSET = 0
DEFAULT_CURSOR: int | None = None
DEFAULT_ASSIGNMENT: int | None = None
DEFAULT_REPORT_FORMAT: ReportFormat = "text"

LimitQuery = Annotated[int, Query(ge=1, le=MAX_LIMIT)]
OffsetQuery = Annotated[int, Query(ge=0, le=MAX_IDENTIFIER)]
CursorQuery = Annotated[int | None, Query(ge=1, le=MAX_IDENTIFIER)]
AssignmentFilter = Annotated[int | None, Query(ge=1, le=MAX_IDENTIFIER)]
ReportFormatQuery = Annotated[ReportFormat, Query()]
CourseIdentifier = Annotated[int, Path(ge=1, le=MAX_IDENTIFIER)]
EnrollmentIdentifier = Annotated[int, Path(ge=1, le=MAX_IDENTIFIER)]
SubmissionIdentifier = Annotated[int, Path(ge=1, le=MAX_IDENTIFIER)]
