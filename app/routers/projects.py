from fastapi import APIRouter, Depends
from sqlmodel import Session, delete, select

from app.database import get_db_session
from app.models import NUMPartner, Project, ProjectCreateWithNUMPartners, ProjectPublic, ProjectPublicWithNUMPartners


router = APIRouter(
    prefix="/projects",
    tags=["projects"]
)

@router.get("/", response_model=list[Project])
async def get_projects(*, session: Session = Depends(get_db_session)):
    pass #TODO

@router.get("/{id}")
async def get_project():
    pass #TODO

@router.post("/", response_model=ProjectPublicWithNUMPartners)
async def create_project(*, session: Session = Depends(get_db_session), project: ProjectCreateWithNUMPartners):
    db_project = Project.model_validate(project.model_dump(exclude={"num_partner"}))
    session.add(db_project)
    session.flush()
    num_partners = project.num_partner
    for num_partner in num_partners:
        db_num_partner = session.exec(select(NUMPartner).where(NUMPartner.display_name == num_partner.display_name)).first()
        if not db_num_partner:
            db_num_partner = NUMPartner.model_validate(num_partner)
            session.add(db_num_partner)
            session.flush()
        db_project.num_partner.append(db_num_partner)
    session.commit()
    session.refresh(db_project)
    return db_project
    

        

    
    