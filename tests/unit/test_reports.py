import pytest

from app.domain.errors import DomainError
from app.services.reports import ReportLine, course_report

LINE_WIDTH = 24


def lines() -> list[ReportLine]:
    return [
        ReportLine(
            student="Иван Иванов",
            attempts=1,
            score=8,
            max_score=10,
            status="graded",
            penalty_percent=0,
        ),
        ReportLine(
            student="Пётр Петров",
            attempts=2,
            score=3,
            max_score=10,
            status="graded",
            penalty_percent=30,
        ),
    ]


def test_text_report_is_stable() -> None:
    expected = "\n".join(
        [
            "Онлайн-курсы: отчёт по курсу",
            "-" * 60,
            f"{'Иван Иванов'.ljust(LINE_WIDTH)} попыток 1, балл 8/10, graded, зачтено, в срок",
            f"{'Пётр Петров'.ljust(LINE_WIDTH)} попыток 2, балл 3/10, graded, "
            "не зачтено, просрочено",
            "-" * 60,
            "Всего решений: 2",
            "Лучший результат: Иван Иванов (8/10)",
            "Итог курса: 55.0 %",
        ]
    )
    assert course_report(lines(), 55.0, "text") == expected + "\n"


def test_csv_report_is_stable() -> None:
    expected = "\n".join(
        [
            "student,attempts,score,max,status,penalty",
            "Иван Иванов,1,8,10,graded,0",
            "Пётр Петров,2,3,10,graded,30",
            "overall,55.0",
        ]
    )
    assert course_report(lines(), 55.0, "csv") == expected + "\n"


def test_empty_text_report_has_no_table() -> None:
    assert course_report([], 0.0, "text") == (
        "Онлайн-курсы: отчёт по курсу\nПока нет ни одного решения\n"
    )


def test_empty_csv_report_keeps_header() -> None:
    assert course_report([], 0.0, "csv") == (
        "student,attempts,score,max,status,penalty\noverall,0.0\n"
    )


def test_unknown_format_is_rejected() -> None:
    with pytest.raises(DomainError, match="xlsx"):
        course_report([], 0.0, "xlsx")


def test_best_line_wins_on_share_of_maximum() -> None:
    rows = [
        ReportLine(
            student="А", attempts=1, score=9, max_score=10, status="graded", penalty_percent=0
        ),
        ReportLine(
            student="Б", attempts=1, score=90, max_score=100, status="graded", penalty_percent=0
        ),
    ]
    assert "Лучший результат: А (9/10)" in course_report(rows, 49.5, "text")


def test_penalty_boundary_is_thirty_percent() -> None:
    rows = [
        ReportLine(
            student="А", attempts=1, score=7, max_score=10, status="graded", penalty_percent=29
        ),
        ReportLine(
            student="Б", attempts=1, score=7, max_score=10, status="graded", penalty_percent=30
        ),
    ]
    marks = [row.rsplit(", ", 1)[-1] for row in course_report(rows, 70.0, "text").splitlines()[2:4]]
    assert marks == ["в срок", "просрочено"]
