import datetime
import logging
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, case, col, func, or_, select

from app.database import get_db_session
from app.models import AuthorPublicationInstitutionLink, Consortium, ConsortiumCreate, ConsortiumPublic, DICAvailability, DICAvailabilityCreate, DICAvailabilityPublic, DataIntegrationCenter, DataIntegrationCenterCreate, DataIntegrationCenterPublic, DataUsageRequest, DataUsageResponse, Institution, InstitutionPublic, InstitutionPublicFull, InstitutionPublicWithCounts, NUMPartner, NUMPartnerCreate, NUMPartnerCreateWithAffiliations, NUMPartnerPublic, NUMPartnerPublicFull, NUMPartnerPublicWithAffiliations, NUMPartnerUpdateFull, Project, PublicationAuthorLink, User
from app.schemas import DICAvailabilityMetric, PaginationParams, DICAvailabilityTimeMetrics
from app.services.helper import update_relationship

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/institutions",
    tags=["institutions"]
)

@router.get("/institutions", response_model=list[InstitutionPublic])
async def get_institutions(
    *,
    session: Session = Depends(get_db_session),
    name_query: list[str] = Query(None),
    sort_by: Literal["id", "display_name"] = Query(default="id"),
    sort_order: Literal["asc", "desc"] = Query(default="asc"),
    pagination: Annotated[PaginationParams, Depends()]
):
    sort_column = col(getattr(Institution, sort_by))
    if sort_order == "desc":
        sort_column = sort_column.desc()

    stmt = select(Institution)
    if name_query is not None:
        stmt = stmt.where(
            or_(*[col(Institution.display_name).contains(q) for q in name_query])
        )
    stmt = stmt.order_by(sort_column).offset(pagination.offset).limit(pagination.limit)
    db_institutions = session.exec(stmt).all()
    return db_institutions

@router.get("/institutions/stats", response_model=list[InstitutionPublicWithCounts])
async def get_institutions_stats(
    *,
    session: Session = Depends(get_db_session),
    name_query: list[str] = Query(None),
    sort_by: Literal["id", "display_name", "publication_count", "author_count"] = Query(default="id"),
    sort_order: Literal["asc", "desc"] = Query(default="asc"),
    pagination: Annotated[PaginationParams, Depends()]
):


    publication_count = func.count(func.distinct(col(PublicationAuthorLink.publication_id))).label("publication_id")
    author_count = func.count(func.distinct(col(PublicationAuthorLink.author_id))).label("author_count")

    if sort_by == "publication_count":
        sort_column = publication_count
    elif sort_by == "author_count":
        sort_column = author_count
    else:
        sort_column = col(getattr(Institution, sort_by))
    if sort_order == "desc":
        sort_column = sort_column.desc()

    stmt = (
        select(Institution, publication_count, author_count)
        .select_from(Institution)
        .join(AuthorPublicationInstitutionLink, col(AuthorPublicationInstitutionLink.institution_id) == col(Institution.id))
        .join(PublicationAuthorLink, col(PublicationAuthorLink.id) == col(AuthorPublicationInstitutionLink.author_publication_id))
    )
    if name_query is not None:
        stmt = stmt.where(
            or_(*[col(Institution.display_name).contains(q) for q in name_query])
        )
    stmt = (
        stmt
        .group_by(col(Institution.id))
        .order_by(sort_column)
        .offset(pagination.offset)
        .limit(pagination.limit)
    )
    results = session.exec(stmt).all()
    return [
        InstitutionPublicWithCounts(
            **insti.model_dump(),
            publication_count=pub_count,
            author_count=author_count
        ) for insti, pub_count, author_count in results
    ]

@router.get("/institutions/{id}", response_model=InstitutionPublicFull)
async def get_institution(id: int, session: Session = Depends(get_db_session)):
    db_institution = session.get(Institution, id)
    if not db_institution:
        raise HTTPException(status_code=404, detail="Institution not found")
    return db_institution

@router.get("/partner", response_model=list[NUMPartnerPublic])
async def get_num_partners(
    *,
    session: Session = Depends(get_db_session),
    pagination: Annotated[PaginationParams, Depends()] 
):
    stmt = select(NUMPartner).offset(pagination.offset).limit(pagination.limit)
    db_num_partners = session.exec(stmt).all()

    return db_num_partners

@router.post("/partner", response_model=NUMPartnerPublicWithAffiliations, description="Create a new NUM Partner and optionally link already existing Institutions")
async def create_num_partner(
    *,
    session: Session = Depends(get_db_session),
    num_partner: NUMPartnerCreateWithAffiliations
):
    stmt = select(NUMPartner).where(NUMPartner.display_name == num_partner.display_name)
    db_num_partner = session.exec(stmt).first()
    if db_num_partner:
        raise HTTPException(409, "NUM Partner with this name already exists")

    db_num_partner = NUMPartner.model_validate(num_partner.model_dump(exclude={"affiliated_institutions"}))
    session.add(num_partner)
    session.flush()
    
    for institution_id in num_partner.affiliated_institutions_ids:
        db_institution = session.get(Institution, institution_id)
        if not db_institution:
            raise HTTPException(404, f"Institution with id {institution_id} not found")
        db_num_partner.affiliated_institutions.append(db_institution)
    
    session.commit()
    session.refresh(num_partner)
    return num_partner

@router.get("/partner/{id}", response_model=NUMPartnerPublicFull)
async def get_num_partner(id: int, session: Session = Depends(get_db_session)):
    db_num_partner = session.get(NUMPartner, id)
    if not db_num_partner:
        raise HTTPException(status_code=404, detail="NUM Partner not found")
    return db_num_partner

#TODO: add endpoint to add members
@router.patch("/partner/{id}", response_model=NUMPartnerPublicFull, description="Update a NUM Partner and its relationships")
async def update_num_partner(
    *,
    id: int,
    session: Session = Depends(get_db_session),
    num_partner: NUMPartnerUpdateFull
):
    db_num_partner = session.get(NUMPartner, id)
    if not db_num_partner:
        raise HTTPException(status_code=404, detail="NUM Partner not found")
    num_partner_data = num_partner.model_dump(exclude_unset=True, exclude={
        "affiliated_institution_ids_add",
        "affiliated_institution_ids_remove",
        "project_ids_add",
        "project_ids_remove",
        #"data_usage_response_ids_add",
        #"data_usage_response_ids_remove",
        #"member_ids_add",
        #"member_ids_remove",
    })
    db_num_partner.sqlmodel_update(num_partner_data)
    
    update_relationship(
        session=session, 
        parent_obj=db_num_partner, 
        relation_attr="affiliated_institutions", 
        model=Institution, 
        ids_to_add=num_partner.affiliated_institution_ids_add, 
        ids_to_remove=num_partner.affiliated_institution_ids_remove
    )

    update_relationship(
        session=session, 
        parent_obj=db_num_partner, 
        relation_attr="projects", 
        model=Project, 
        ids_to_add=num_partner.project_ids_add, 
        ids_to_remove=num_partner.project_ids_remove
    )    
    
    #update_relationship(
    #    session=session, 
    #    parent_obj=db_num_partner, 
    #    relation_attr="data_usage_responses", 
    #    model=DataUsageResponse, 
    #    ids_to_add=num_partner.data_usage_response_ids_add, 
    #    ids_to_remove=num_partner.data_usage_response_ids_remove
    #)

    #update_relationship(
    #    session=session, 
    #    parent_obj=db_num_partner, 
    #    relation_attr="members", 
    #    model=User, 
    #    ids_to_add=num_partner.member_ids_add, 
    #    ids_to_remove=num_partner.member_ids_remove
    #)

    session.commit()
    session.refresh(db_num_partner)
    return db_num_partner
    

@router.get("/data-integration-centers", response_model=list[DataIntegrationCenterPublic])
async def get_data_integration_centers(
    *,
    session: Session = Depends(get_db_session),
    pagination: Annotated[PaginationParams, Depends()] 
):
    stmt = select(DataIntegrationCenter).offset(pagination.offset).limit(pagination.limit)
    db_data_integrations_centers = session.exec(stmt).all()

    return db_data_integrations_centers

@router.post("/data-integration-centers", response_model=DataIntegrationCenterPublic)
async def create_data_integration_centers(
    *,
    session: Session = Depends(get_db_session),
    data_integration_center: DataIntegrationCenterCreate
):
    db_dic = session.exec(
        select(DataIntegrationCenter)
        .where(DataIntegrationCenter.display_name == data_integration_center.display_name)
    ).first()

    if db_dic:
        raise HTTPException(409, "Data integration center already exists")

    db_dic = DataIntegrationCenter.model_validate(data_integration_center)

    if data_integration_center.consortium_id:
        db_consortium = session.get(Consortium, data_integration_center.consortium_id)
        if not db_consortium:
            raise HTTPException(404, "Consortium does not exist")
        db_dic.consortium = db_consortium
    
    session.add(db_dic)
    session.commit()
    session.refresh(db_dic)

    return db_dic

@router.get("/data-integration-centers/availabilities/aggregated", response_model=list[DICAvailabilityTimeMetrics], tags=["dashboard"])
async def get_dic_availabilities_aggregated(
    *, 
    session: Session = Depends(get_db_session),
    year: int | None = Query(None),
    month: int | None = Query(None),
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None)
):
    if not year:
        level = "year"
    elif year and not month:
        level = "month"
    else:
        level = "day"
    date_col = col(DICAvailability.date)
    year_col = func.extract("year", date_col).label("year")
    month_col = func.extract("month", date_col).label("month")
    day_col = func.extract("day", date_col).label("day")

    group_cols = [DICAvailability.data_integration_center_id, year_col]
    if level in ("month", "day"):
        group_cols.append(month_col)
    if level == "day":
        group_cols.append(day_col)

    stmt = (
        select(*[
            *group_cols, 
            func.sum(case((DICAvailability.available == True, 1), else_=0)).label("uptime"),
            func.count(col(DICAvailability.id)).label("total")
        ])
        .group_by(*group_cols)
    )

    if year is not None:
        stmt = stmt.where(year_col == year)
    if month is not None:
        stmt = stmt.where(month_col == month)

    if start_date:
        stmt = stmt.where(date_col >= start_date)
    if end_date:
        stmt = stmt.where(date_col <= end_date)

    rows = session.exec(stmt).all()
    logger.error(rows)

    time_buckets: dict[tuple[int, int | None, int | None], dict[int, float]] = {}
    
    for row in rows:
        y = int(row.year)
        m = int(row.month) if level in ("month", "day") else None
        d = int (row.day) if level == "day" else None
        key = (y, m, d)

        dic_id = int(row.data_integration_center_id)

        percent = float(row.uptime / row.total)
        if key not in time_buckets:
            time_buckets[key] = {}
        
        time_buckets[key][dic_id] = percent
    
    return [
        DICAvailabilityTimeMetrics(
            year=y,
            month=m,
            day=d,
            data_integration_centers=[
                DICAvailabilityMetric(
                    data_integration_center_id=data_integration_center_id,
                    percent=percent
                ) for data_integration_center_id, percent in sorted(metrics.items())
            ]
        ) for (y, m, d), metrics in sorted(time_buckets.items())
    ]
    return []

@router.post("/data-integration-centers/availabilities", response_model=DICAvailabilityPublic)
async def create_dic_availability(*, session: Session = Depends(get_db_session), availability: DICAvailabilityCreate):
    db_availability = session.exec(
        select(DICAvailability)
        .where(DICAvailability.date == availability.date)
        .where(DICAvailability.data_integration_center_id == availability.data_integration_center_id)
    ).first()
    if db_availability:
        raise HTTPException(409, "Availability already exists for this DIC and date")
    
    db_dic = session.get(DataIntegrationCenter, availability.data_integration_center_id)

    if not db_dic:
        raise HTTPException(404, "Data integration center not found")
    
    db_availability = DICAvailability.model_validate(availability)
    
    session.add(db_availability)
    session.commit()
    session.refresh(db_availability)
    
    return db_availability



@router.get("/consortium", response_model=ConsortiumPublic)
async def get_consortium_by_name(
    *,
    session: Session = Depends(get_db_session),
    display_name: str = Query(default="")
):
    db_consortium = session.exec(
        select(Consortium)
        .where(Consortium.display_name == display_name)
    ).first()

    if not db_consortium:
        raise HTTPException(404, "Consortium not found")
    
    return db_consortium


@router.post("/consortiums", response_model=ConsortiumPublic)
async def create_consortium(
    *,
    session: Session = Depends(get_db_session),
    consortium: ConsortiumCreate
):
    db_consortium = session.exec(
        select(Consortium)
        .where(Consortium.display_name == consortium.display_name)
    ).first()

    if db_consortium:
        raise HTTPException(409, "Consortium already exists")
    
    db_consortium = Consortium.model_validate(consortium)

    session.add(db_consortium)
    session.commit()
    session.refresh(db_consortium)
    
    return db_consortium