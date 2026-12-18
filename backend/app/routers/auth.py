from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..rate_limit import RATE_LIMIT_RESPONSE, login_limiter, rate_limit, register_limiter
from ..schemas import ErrorOut, LoginIn, RegisterIn, TokenOut, UserOut
from ..security import AUTH_RESPONSES, create_access_token, current_user, hash_password, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def _token(user: User) -> TokenOut:
    return TokenOut(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


@router.post(
    "/register",
    response_model=TokenOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account",
    description="Registers a user (password stored as salted PBKDF2-SHA256) and returns an access token right away.",
    dependencies=[rate_limit(register_limiter)],
    responses={
        409: {"model": ErrorOut, "description": "Email already registered",
              "content": {"application/json": {"example": {"detail": "Email already registered"}}}},
        **RATE_LIMIT_RESPONSE,
    },
)
def register(body: RegisterIn, db: Session = Depends(get_db)) -> TokenOut:
    user = User(email=body.email, name=body.name.strip(), password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered") from None
    return _token(user)


@router.post(
    "/login",
    response_model=TokenOut,
    summary="Log in",
    description="Exchanges email + password for a JWT (HS256). Demo account: `demo@shortpulse.dev` / `Demo1234!`.",
    dependencies=[rate_limit(login_limiter)],
    responses={
        401: {"model": ErrorOut, "description": "Wrong credentials",
              "content": {"application/json": {"example": {"detail": "Invalid email or password"}}}},
        **RATE_LIMIT_RESPONSE,
    },
)
def login(body: LoginIn, db: Session = Depends(get_db)) -> TokenOut:
    user = db.scalar(select(User).where(User.email == body.email))
    # Same message for unknown email and wrong password: no account enumeration.
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password")
    return _token(user)


@router.get("/me", response_model=UserOut, summary="Current user", responses=AUTH_RESPONSES)
def me(user: User = Depends(current_user)) -> User:
    return user
