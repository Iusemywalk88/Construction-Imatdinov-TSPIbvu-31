from dataclasses import dataclass
from enum import StrEnum

from app.domain.errors import DomainError

FULL_NAME_MAX_LENGTH = 120
PASSWORD_MIN_LENGTH = 8


class Role(StrEnum):
    STUDENT = "student"
    TEACHER = "teacher"
    ADMIN = "admin"


@dataclass(slots=True)
class User:
    full_name: str
    email: str
    role: Role
    password_hash: str
    id: int | None = None

    def __post_init__(self) -> None:
        name = self.full_name.strip()
        if not name:
            raise DomainError("Имя пользователя не может быть пустым")
        if len(name) > FULL_NAME_MAX_LENGTH:
            raise DomainError(f"Имя длиннее {FULL_NAME_MAX_LENGTH} символов")
        self.full_name = name
        self.email = self.email.strip().lower()
        if "@" not in self.email or self.email.startswith("@"):
            raise DomainError("Email должен содержать имя и домен")
        if not self.password_hash:
            raise DomainError("Пользователь без пароля не создаётся")

    def is_student(self) -> bool:
        return self.role is Role.STUDENT

    def is_teacher(self) -> bool:
        return self.role is Role.TEACHER

    def is_admin(self) -> bool:
        return self.role is Role.ADMIN


def ensure_password_strength(password: str) -> None:
    if len(password) < PASSWORD_MIN_LENGTH:
        raise DomainError(f"Пароль короче {PASSWORD_MIN_LENGTH} символов")
    if password.strip() != password:
        raise DomainError("Пароль не может начинаться или заканчиваться пробелом")
