from app.domain.errors import AuthenticationError, ConflictError, NotFoundError
from app.domain.ports import Clock, Page, PasswordHasher, UserRepository
from app.domain.users import Role, User, ensure_password_strength


class UserService:
    def __init__(self, users: UserRepository, passwords: PasswordHasher, clock: Clock) -> None:
        self._users = users
        self._passwords = passwords
        self._clock = clock

    def register(
        self, full_name: str, email: str, password: str, role: Role = Role.STUDENT
    ) -> User:
        ensure_password_strength(password)
        normalized = email.strip().lower()
        if self._users.find_by_email(normalized) is not None:
            raise ConflictError(f"Пользователь с email {normalized} уже зарегистрирован")
        user = User(
            full_name=full_name,
            email=normalized,
            role=role,
            password_hash=self._passwords.hash(password),
        )
        return self._users.add(user)

    def authenticate(self, email: str, password: str) -> User:
        user = self._users.find_by_email(email.strip().lower())
        if user is None or not self._passwords.verify(user.password_hash, password):
            raise AuthenticationError("Неверный email или пароль")
        return user

    def get(self, user_id: int) -> User:
        user = self._users.get(user_id)
        if user is None:
            raise NotFoundError(f"Пользователь {user_id} не найден")
        return user

    def page(self, *, limit: int, offset: int) -> Page[User]:
        return self._users.page(limit=limit, offset=offset)
