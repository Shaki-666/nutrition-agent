from hmac import compare_digest
from hashlib import sha256

from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import api_token


bearer = HTTPBearer(auto_error=False)


def require_api_token(credentials: HTTPAuthorizationCredentials | None = Security(bearer)):
    expected = api_token()
    if expected is None:
        return
    if credentials is None or credentials.scheme.lower() != "bearer" or not compare_digest(credentials.credentials, expected):
        raise HTTPException(status_code=401, detail="invalid or missing API token")


def require_agent_owner(credentials: HTTPAuthorizationCredentials | None = Security(bearer)) -> str:
    if api_token() is None:
        raise HTTPException(status_code=503, detail="Agent 需要先在后端配置个人 NUTRITION_API_TOKEN")
    require_api_token(credentials)
    return sha256(("nutrition-agent-action:" + credentials.credentials).encode()).hexdigest()
