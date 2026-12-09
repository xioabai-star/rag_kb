"""账号注册、登录与当前身份的 HTTP 入口。"""

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm

from app.routers.security import get_current_user
from app.bootstrap import get_auth_service
from app.schemas.auth import RegisterRequest
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register")
async def register(
    req: RegisterRequest, service: AuthService = Depends(get_auth_service)
) -> dict:
    return await service.register(req.username, req.password, req.role)


@router.post("/login")
async def login(
    form: OAuth2PasswordRequestForm = Depends(),
    service: AuthService = Depends(get_auth_service),
) -> dict:
    return await service.login(form.username, form.password)


@router.get("/me")
async def me(current_user: dict = Depends(get_current_user)) -> dict:
    return {
        "user_id": current_user["sub"],
        "username": current_user["username"],
        "role": current_user["role"],
    }
