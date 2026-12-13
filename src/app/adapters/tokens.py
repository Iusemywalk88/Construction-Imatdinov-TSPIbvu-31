from datetime import timedelta

import jwt

from app.domain.errors import DomainError
from app.domain.ports import Clock
from app.domain.users import User

TOKEN_ALGORITHM = "HS256"


class JwtAccessTokens:
    def __init__(self, secret_key: str, ttl_seconds: int, clock: Clock) -> None:
        self._secret_key = secret_key
        self._ttl_seconds = ttl_seconds
        self._clock = clock

    def issue(self, user: User) -> str:
        if user.id is None:
            raise DomainError("Токен выдаётся только сохранённому пользователю")
        issued_at = self._clock.now()
        payload = {
            "sub": str(user.id),
            "role": str(user.role),
            "iat": issued_at,
            "exp": issued_at + timedelta(seconds=self._ttl_seconds),
        }
        return jwt.encode(payload, self._secret_key, algorithm=TOKEN_ALGORITHM)

    def subject(self, token: str) -> int | None:
        try:
            decoded = jwt.decode(token, self._secret_key, algorithms=[TOKEN_ALGORITHM])
        except jwt.PyJWTError:
            return None
        subject = decoded.get("sub")
        if not isinstance(subject, str):
            return None
        try:
            return int(subject)
        except ValueError:
            return None
