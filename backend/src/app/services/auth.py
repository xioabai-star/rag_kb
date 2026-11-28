"""账号注册、登录与身份验证。"""

import logging

import jwt

from app.infrastructure.security import (
    create_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.repositories.user import UserStore
from app.services.errors import AuthenticationError, InvalidInputError

logger = logging.getLogger(__name__)


class AuthService:
    def __init__(self, users: UserStore):
        self.users = users

    async def register(self, username: str, password: str, role: str) -> dict:
        if await self.users.get_by_username(username):
            raise InvalidInputError("用户名已存在")
        user = await self.users.create(username, hash_password(password), role)
        logger.info("新用户注册: %s (role=%s)", username, role)
        return user

    async def login(self, username: str, password: str) -> dict:
        user = await self.users.get_by_username(username)
        if not user or not verify_password(password, user["password_hash"]):
            raise AuthenticationError("用户名或密码错误")
        return {
            "access_token": create_token(user),
            "token_type": "bearer",
            "user": {key: user[key] for key in ("user_id", "username", "role")},
        }

    def authenticate_token(self, token: str) -> dict:
        try:
            return decode_token(token)
        except jwt.InvalidTokenError as error:
            raise AuthenticationError("token 无效或已过期") from error
