"""HTTP Bearer 身份依赖。"""

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.bootstrap import get_auth_service
from app.services.auth import AuthService
from app.services.errors import AuthenticationError

_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    auth: AuthService = Depends(get_auth_service),
) -> dict:
    if credentials is None:
        raise AuthenticationError("未登录")
    return auth.authenticate_token(credentials.credentials)
