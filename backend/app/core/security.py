"""JWT authentication and role-based access dependencies for Insight360."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.app.core.config import get_settings

security_scheme = HTTPBearer(auto_error=False)

# Demo users for portfolio/local execution (override via IdP in production)
DEMO_USERS: Dict[str, Dict[str, str]] = {
    "exec@meridian.demo": {
        "password": "insight360-exec",
        "role": "executive",
        "full_name": "Elena Vance (VP Strategy)",
    },
    "risk@meridian.demo": {
        "password": "insight360-risk",
        "role": "risk_analyst",
        "full_name": "Marcus Chen (Lead Risk Analyst)",
    },
}


def create_access_token(subject: str, role: str, full_name: str) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {
        "sub": subject,
        "role": role,
        "name": full_name,
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def authenticate_demo_user(email: str, password: str) -> Dict[str, str] | None:
    user = DEMO_USERS.get(email.strip().lower())
    if not user or user["password"] != password:
        return None
    return {"email": email.strip().lower(), "role": user["role"], "full_name": user["full_name"]}


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),
) -> Dict[str, str]:
    """Validate Bearer JWT token."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Call POST /api/v1/auth/login first.",
        )
    settings = get_settings()
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        return {
            "email": str(payload.get("sub", "")),
            "role": str(payload.get("role", "executive")),
            "full_name": str(payload.get("name", "User")),
        }
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired token: {exc}",
        ) from exc
