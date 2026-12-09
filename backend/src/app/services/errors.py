"""业务失败类型，由 HTTP 入口映射为响应。"""


class ServiceError(Exception):
    """可向调用方说明的业务失败。"""


class InvalidInputError(ServiceError):
    """输入不满足业务要求。"""


class AuthenticationError(ServiceError):
    """身份验证失败。"""


class AccessDeniedError(ServiceError):
    """当前用户无权操作目标数据。"""


class NotFoundError(ServiceError):
    """目标数据不存在。"""


class ConflictError(ServiceError):
    """请求与业务数据的当前状态冲突。"""
