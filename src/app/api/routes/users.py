from fastapi import APIRouter, status

from app.api.deps import CurrentUser, UserServiceDep
from app.api.params import DEFAULT_OFFSET, DEFAULT_PAGE_SIZE, LimitQuery, OffsetQuery
from app.api.schemas import UserCreate, UserPage, UserRead, user_out
from app.domain.errors import ForbiddenError
from app.domain.users import Role

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", status_code=status.HTTP_201_CREATED, summary="Регистрация пользователя")
def register_user(payload: UserCreate, service: UserServiceDep) -> UserRead:
    user = service.register(payload.full_name, payload.email, payload.password, Role(payload.role))
    return user_out(user)


@router.get("/me", summary="Профиль текущего пользователя")
def read_profile(actor: CurrentUser) -> UserRead:
    return user_out(actor)


@router.get("", summary="Список пользователей")
def list_users(
    actor: CurrentUser,
    service: UserServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_SIZE,
    offset: OffsetQuery = DEFAULT_OFFSET,
) -> UserPage:
    if not actor.is_admin():
        raise ForbiddenError("Список пользователей доступен администратору")
    page = service.page(limit=limit, offset=offset)
    return UserPage(
        items=[user_out(user) for user in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )
