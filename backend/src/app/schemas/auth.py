"""认证请求结构。"""

from pydantic import BaseModel


class RegisterRequest(BaseModel):
    username: str
    password: str
    role: str = "employee"
