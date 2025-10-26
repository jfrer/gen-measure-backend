from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, delete, select

from app.database import get_db_session
from app.models import NUMPartner, Project, ProjectCreate, ProjectCreateWithNUMPartners, ProjectMembership, ProjectMembershipCreate, ProjectMembershipPublic, ProjectPublic, ProjectPublicFull, ProjectPublicWithNUMPartners, User, UserPublic
from app.schemas import PaginationParams


router = APIRouter(
    prefix="/projects",
    tags=["projects"]
)

@router.get("/", response_model=list[ProjectPublic])
async def get_projects(
    *, 
    session: Session = Depends(get_db_session),
    pagination: Annotated[PaginationParams, Depends()]
):
    db_projects = session.exec(select(Project).offset(pagination.offset).limit(pagination.limit)).all()
    return db_projects

@router.post("/", response_model=ProjectPublic)
async def create_project(*, 
        session: Session = Depends(get_db_session), 
        project: ProjectCreate#ProjectCreateWithNUMPartners
    ):
    db_project = Project.model_validate(project.model_dump())
    #db_project = Project.model_validate(project.model_dump(exclude={"num_partner"}))
    session.add(db_project)
    #session.flush()
    #num_partners = project.num_partner
    #for num_partner in num_partners:
    #    db_num_partner = session.exec(select(NUMPartner).where(NUMPartner.display_name == num_partner.display_name)).first()
    #    if not db_num_partner:
    #        db_num_partner = NUMPartner.model_validate(num_partner)
    #        session.add(db_num_partner)
    #        session.flush()
    #    db_project.num_partner.append(db_num_partner)
    session.commit()
    session.refresh(db_project)
    return db_project

@router.patch("/members/add", response_model=ProjectPublicFull)
async def add_member(
    *, 
    id: int, 
    session: Session = Depends(get_db_session), 
    membership: ProjectMembershipCreate
):
    db_project = session.get(Project, membership.project_id)
    if not db_project:
        raise HTTPException(404, "Project not found")
    
    db_user = session.get(User, membership.user_id)
    if not db_user:
        raise HTTPException(404, "User not found")
    
    db_membership = ProjectMembership.model_validate(membership)
    if db_membership not in db_project.memberships:
        db_project.memberships.append(db_membership)
    
    session.commit()
    session.refresh(db_project)
    return db_project

#TODO: update to new membership model
#@router.patch("/members/update", response_model=ProjectPublicFull)
#async def remove_member(
#    *, 
#    id: int, 
#    session: Session = Depends(get_db_session),
#):
#    db_project = session.get(Project, id)
#    if not db_project:
#        raise HTTPException(404, "Project not found")
#    
#    db_user = session.get(User, member_id)
#    if not db_user:
#        raise HTTPException(404, "User not found")
#    
#    if db_user in db_project.members:
#        db_project.members.remove(db_user)
#
#    session.commit()
#    session.refresh(db_project)
#
#    return db_project


@router.get("/{id}")
async def get_project(id: int, session: Session = Depends(get_db_session)):
    db_project = session.get(Project, id)
    if not db_project:
        raise HTTPException(404, "Project not found")
    return db_project

@router.get("/{id}/members", response_model=list[ProjectMembershipPublic])
async def get_members(id: int, session: Session = Depends(get_db_session)):
    db_project = session.get(Project, id)
    if not db_project:
        raise HTTPException(404, "Project not found")
    return db_project.memberships



    
    