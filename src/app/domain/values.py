import re
from dataclasses import dataclass

from app.domain.errors import DomainError

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$")
EMAIL_MAX_LENGTH = 254


@dataclass(frozen=True, slots=True)
class Email:
    value: str

    def __post_init__(self) -> None:
        normalized = self.value.strip().lower()
        if not normalized or len(normalized) > EMAIL_MAX_LENGTH:
            raise DomainError("Email не может быть пустым или длиннее 254 символов")
        if EMAIL_PATTERN.fullmatch(normalized) is None:
            raise DomainError(f"Некорректный email: {normalized}")
        object.__setattr__(self, "value", normalized)

    def __str__(self) -> str:
        return self.value
