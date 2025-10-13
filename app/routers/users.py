from fastapi import APIRouter


router = APIRouter(
    prefix="/users",
    tags=["users"]
)

#user und user logins