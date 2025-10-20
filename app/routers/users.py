from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.database import get_db_session
from app.models import User, UserCreate, UserLoginLog, UserLoginLogCreateWithExternalID, UserLoginLogPublic, UserPublic
from app.schemas import PaginationParams


router = APIRouter(
    prefix="/users",
    tags=["users"]
)

#user und user logins

@router.get("/", response_model=list[UserPublic])
async def get_users(
    *, 
    session: Session = Depends(get_db_session),
    pagination: Annotated[PaginationParams, Depends()]
):
    stmt = select(User).offset(pagination.offset).limit(pagination.limit)
    db_users = session.exec(stmt).all()
    return db_users

@router.post("/", response_model=UserPublic)
async def create_user(
    *, 
    session: Session = Depends(get_db_session),
    user: UserCreate
):
    db_user = session.exec(select(User).where(User.external_id == user.external_id))
    if db_user:
        raise HTTPException(409, "User already exists")
    db_user = User.model_validate(user)
    session.add(db_user)
    session.commit()
    session.refresh(db_user)
    return db_user

@router.get("/{id}", response_model=UserPublic)
async def get_user(
    id: int,
    session: Session = Depends(get_db_session)
):
    db_user = session.get(User, id)
    if not db_user:
        raise HTTPException(status_code=404, detail="User not found")
    return db_user

@router.get("/external-id/{external_id}", response_model=UserPublic)
async def get_user_by_external_id(
    external_id: str,
    session: Session = Depends(get_db_session)
):
    db_user = session.exec(select(User).where(User.external_id == external_id)).first()
    if not db_user:
        raise HTTPException(404, "User not found")
    return db_user


@router.get("/{user_id}/logs", response_model=list[UserLoginLogPublic])
async def get_login_logs(
    *,
    user_id: int,
    session: Session = Depends(get_db_session),
    pagination: Annotated[PaginationParams, Depends()]
):
    db_user_login_logs = session.exec(
        select(UserLoginLog)
        .where(UserLoginLog.user_id == user_id)
        .offset(pagination.offset)
        .limit(pagination.limit)
    ).all()

    return db_user_login_logs

@router.post("/logs", response_model=UserLoginLogPublic)
async def create_login_log(
    *,
    session: Session = Depends(get_db_session),
    login_log: UserLoginLogCreateWithExternalID
):
    db_user = None
    if login_log.user_id:
        db_user = session.get(User, id)
    elif login_log.external_id:
        db_user = session.exec(
            select(User).where(User.external_id == login_log.external_id)
        ).first()
    else: 
        raise HTTPException(409, "No user id or external user id provided")
    
    if not db_user:
        raise HTTPException(404, "User not found")
    extra_data = { "user_id": db_user.id }
    db_login_log = UserLoginLog.model_validate(login_log.model_dump(exclude={"external_id"}), update=extra_data)

    session.add(db_login_log)
    session.commit()
    session.refresh(db_login_log)
    return db_login_log
