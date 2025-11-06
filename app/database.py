from pathlib import Path
from sqlmodel import SQLModel, Session, create_engine
from . import models #required for table creation

basedir = Path(__file__).parent.absolute()

sqlite_file_name = f"{basedir}/database.db"
sqlite_url = f"sqlite:///{sqlite_file_name}"

connect_args = {"check_same_thread": False}
engine = create_engine(sqlite_url, echo=True, connect_args=connect_args)

#Fast API dependency for session, see https://sqlmodel.tiangolo.com/tutorial/fastapi/session-with-dependency/#use-the-dependency
# use as function param, session: Session = Depends(get_db_session)
def get_db_session():
    with Session(engine) as session:
        yield session

def create_db_and_tables():
    #models.GovernanceUpdate.__table__.drop(engine)
    #models.GovernanceUpdateIncidentLink.__table__.drop(engine)
    #models.SupportRequest.__table__.drop(engine)
    #models.SupportRequestStatus.__table__.drop(engine)
    #models.SupportRequestFeedback.__table__.drop(engine)
    SQLModel.metadata.create_all(engine)