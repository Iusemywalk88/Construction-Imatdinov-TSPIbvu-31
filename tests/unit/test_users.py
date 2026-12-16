import pytest

from app.domain.errors import AuthenticationError, ConflictError, DomainError, NotFoundError
from app.domain.users import Role, User, ensure_password_strength
from app.domain.values import Email
from app.services.users import UserService


def test_registration_stores_user_with_id(user_service: UserService) -> None:
    user = user_service.register("  Иван Иванов ", " Student@Example.COM ", "strong-pass")
    assert (user.id, user.full_name, str(user.email)) == (1, "Иван Иванов", "student@example.com")
    assert user.role is Role.STUDENT


def test_duplicate_email_is_rejected(user_service: UserService) -> None:
    user_service.register("Иван", "student@example.com", "strong-pass")
    with pytest.raises(ConflictError, match="уже зарегистрирован"):
        user_service.register("Пётр", "STUDENT@example.com", "strong-pass")


@pytest.mark.parametrize("password", ["short", "", "  padded  "])
def test_weak_passwords_are_rejected(user_service: UserService, password: str) -> None:
    with pytest.raises(DomainError):
        user_service.register("Иван", "student@example.com", password)


def test_password_hash_is_not_the_password(user_service: UserService) -> None:
    user = user_service.register("Иван", "student@example.com", "strong-pass")
    assert "strong-pass" not in user.password_hash


def test_authentication_accepts_valid_password(user_service: UserService) -> None:
    created = user_service.register("Иван", "student@example.com", "strong-pass")
    assert user_service.authenticate("student@example.com", "strong-pass") == created


@pytest.mark.parametrize(
    ("email", "password"), [("student@example.com", "wrong"), ("ghost@example.com", "strong-pass")]
)
def test_authentication_rejects_invalid_credentials(
    user_service: UserService, email: str, password: str
) -> None:
    user_service.register("Иван", "student@example.com", "strong-pass")
    with pytest.raises(AuthenticationError):
        user_service.authenticate(email, password)


def test_missing_user_raises_not_found(user_service: UserService) -> None:
    with pytest.raises(NotFoundError):
        user_service.get(42)


def test_page_returns_requested_slice(user_service: UserService) -> None:
    for index in range(3):
        user_service.register(f"Студент {index}", f"s{index}@example.com", "strong-pass")
    page = user_service.page(limit=2, offset=1)
    assert (page.total, page.limit, page.offset) == (3, 2, 1)
    assert [str(item.email) for item in page.items] == ["s1@example.com", "s2@example.com"]
    assert page.has_more is False


def test_user_rejects_blank_name() -> None:
    with pytest.raises(DomainError, match="не может быть пустым"):
        User(full_name="  ", email=Email("a@b.ru"), role=Role.STUDENT, password_hash="hash")


@pytest.mark.parametrize("raw", ["ivan", "ivan@", "@example.com", "ivan@example", "a@b", "  "])
def test_email_value_object_rejects_broken_addresses(raw: str) -> None:
    with pytest.raises(DomainError):
        Email(raw)


def test_email_value_object_normalizes_case_and_spaces() -> None:
    assert Email("  Ivan@Example.COM ").value == "ivan@example.com"


def test_role_predicates() -> None:
    admin = User(
        full_name="Админ",
        email=Email("admin@example.com"),
        role=Role.ADMIN,
        password_hash="h",
    )
    assert admin.is_admin()
    assert not admin.is_teacher()
    assert not admin.is_student()


def test_password_strength_accepts_long_value() -> None:
    ensure_password_strength("12345678")
