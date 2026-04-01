from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from src.app.core.config import settings
from src.app.core.security import create_access_token, hash_password, verify_password
from src.app.db.repositories import UsersRepository
from src.app.models.users import TokenResponse, UserCreate, UserOut
from src.app.core.deps import (
    get_tasks_repo,
    get_users_repo,
    get_news_importer,
    get_mongo_db,
    get_mongo_client
)

router = APIRouter()


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
async def register(user: UserCreate, users: UsersRepository = Depends(get_users_repo)):
    if not user.email or "@" not in user.email:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid email format",
        )
    existing_user = await users.get_by_email(str(user.email))
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email already registered"
        )
    '''Хэширование пароля использует passlib с алгоритмом bcrypt. 
     Проверка пароля производится через verify_password, что соответствует современным стандартам безопасности
     Функции описаны в модуле security.py'''
    hashed = hash_password(user.password)
    new_user = await users.create(email=str(user.email), password_hash=hashed)
    return UserOut(id=new_user["id"], email=new_user['email'])


@router.post("/jwt/login", response_model=TokenResponse)
async def login(user: UserCreate, users: UsersRepository = Depends(get_users_repo)):
    if not user.email or not user.password:
        raise HTTPException(status_code=401, detail='Invalid credentials')
    db_users = await users.get_by_email(str(user.email))
    if not db_users or not verify_password(user.password, db_users['password_hash']):
        raise HTTPException(status_code=401, detail='Invalid credentials')
    token = create_access_token(str(db_users['id']))
    expires_in = int(settings.access_token_timedelta.total_seconds())
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in
    )
