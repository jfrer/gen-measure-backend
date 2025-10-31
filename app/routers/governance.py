import datetime
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, col, func, select

from app.database import get_db_session
from app.models import GovernanceIncident, GovernanceIncidentCreate, GovernanceIncidentPublic, GovernanceIncidentPublicWithUpdates, GovernanceUpdate, GovernanceUpdateCreate, GovernanceUpdateCreateWithIncidentLinks, GovernanceUpdateIncidentLink, GovernanceUpdatePublic, GovernanceUpdatePublicWithIncidents


router = APIRouter(
    prefix="/governance",
    tags=["governance"]
)

@router.get("/updates", response_model=list[GovernanceUpdatePublicWithIncidents], tags=["dashboard"])
async def get_governance_updates(
    *,
    session: Session = Depends(get_db_session),
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None)
):
    stmt = select(GovernanceUpdate)

    if start_date:
        stmt = stmt.where(GovernanceIncident.timestamp_utc >= start_date)
    if end_date:
        stmt = stmt.where(GovernanceIncident.timestamp_utc <= end_date)

    return session.exec(stmt).all()

@router.post("/updates", response_model=GovernanceUpdatePublicWithIncidents)
async def create_governance_update(
    *,
    session: Session = Depends(get_db_session),
    update: GovernanceUpdateCreateWithIncidentLinks
):
    db_update = session.exec(
        select(GovernanceUpdate)
        .where(GovernanceUpdate.timestamp_utc == update.timestamp_utc)
        .where(GovernanceUpdate.title == update.title)
    ).first()

    if db_update:
        raise HTTPException(409, "There already is a governance incident with this timestamp and title")

    db_update = GovernanceUpdate.model_validate(update.model_dump(exclude={"incident_ids"}))

    session.add(db_update)
    session.flush()

    for incident_id in update.incident_ids:
        db_incident = session.get(GovernanceIncident, incident_id)
        if not db_incident:
            raise HTTPException(404, f"Governance Incident with id {incident_id} not found")
        db_update.incidents.append(db_incident)
    
    session.commit()
    session.refresh(db_update)
    return db_update

@router.get("/incidents", response_model=list[GovernanceIncidentPublic])
async def get_governance_incidents(
    *,
    session: Session = Depends(get_db_session),
    start_date: datetime.date | None = Query(None),
    end_date: datetime.date | None = Query(None),
    updates_count: int | None = Query(None),
):
    stmt = select(GovernanceIncident)

    if start_date:
        stmt = stmt.where(GovernanceIncident.timestamp_utc >= start_date)
    if end_date:
        stmt = stmt.where(GovernanceIncident.timestamp_utc <= end_date)
    if updates_count is not None:
        stmt = (
            stmt.outerjoin(
                GovernanceUpdateIncidentLink, 
                col(GovernanceUpdateIncidentLink.incident_id) == GovernanceIncident.id
            )
            .group_by(col(GovernanceIncident.id))
            .having(func.count(col(GovernanceUpdateIncidentLink.update_id)) == updates_count)
        )
    return session.exec(stmt).all()

@router.post("/incidents", response_model=GovernanceIncidentPublic)
async def create_governance_incident(
    *,
    session: Session = Depends(get_db_session),
    incident: GovernanceIncidentCreate
):
    db_incident = session.exec(
        select(GovernanceIncident)
        .where(GovernanceIncident.timestamp_utc == incident.timestamp_utc)
        .where(GovernanceIncident.title == incident.title)
    ).first()
    if db_incident:
        raise HTTPException(409, "There already is a governance incident with this timestamp and title")
    
    db_incident = GovernanceIncident.model_validate(incident)
    
    session.add(db_incident)
    session.commit()
    session.refresh(db_incident)
    return db_incident

@router.get("/incidents/{id}", response_model=GovernanceIncidentPublicWithUpdates)
async def get_governance_incident(
    id: int,
    session: Session = Depends(get_db_session)
):
    db_incident = session.get(GovernanceIncident, id)
    if not db_incident:
        raise HTTPException(404, "Governance Incident not found")
    return db_incident
