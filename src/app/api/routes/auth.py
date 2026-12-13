from fastapi import APIRouter

from app.api.deps import SettingsDep, TokensDep, UserServiceDep
from app.api.schemas import TokenRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/token", summary="Вход по email и паролю")
def issue_token(
    payload: TokenRequest,
    service: UserServiceDep,
    tokens: TokensDep,
    settings: SettingsDep,
) -> TokenResponse:
    user = service.authenticate(payload.email, payload.password)
    return TokenResponse(
        access_token=tokens.issue(user),
        token_type="Bearer",
        expires_in=settings.token_ttl_seconds,
    )
