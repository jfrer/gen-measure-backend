import datetime
from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped
from sqlmodel import JSON, CheckConstraint, Column, Enum, SQLModel, Field, Relationship

from app.enums import get_enum_values, DataUsageRequestType, WorkshopType, PresentationType, MedicalGuidelineLevel, MediaResonanceClassification

class AuthorPublicationInstitutionLink(SQLModel, table=True):
    author_publication_id: int | None = Field(default=None, foreign_key="publicationauthorlink.id", primary_key=True)
    institution_id: int | None = Field(default=None, foreign_key="institution.id", primary_key=True)

class PublicationAuthorLinkBase(SQLModel):
    publication_id: int | None = Field(default=None, foreign_key="publication.id", index=True)
    author_id: int | None = Field(default=None, foreign_key="author.id", index=True)
    author_affilations_raw: list[str] = Field(sa_column=Column(JSON))
    author_position: str #possibly update to enum

class PublicationAuthorLink(PublicationAuthorLinkBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    author_affiliations: list["Institution"] = Relationship(back_populates="author_publications_links", link_model=AuthorPublicationInstitutionLink)
    author: "Author" = Relationship(back_populates="publication_links")
    publication: "Publication" = Relationship(back_populates="author_links")

    __table_args__ = (
        UniqueConstraint("publication_id", "author_id", name="uq_pub_author"),
    )

class PublicationAuthorLinkPublic(PublicationAuthorLinkBase):
    id: int

class PublicationAutorLinkPublicWithAffiliations(PublicationAuthorLinkPublic):
    author_affiliations: list["InstitutionPublic"] = []

class PublicationAuthorLinkPublicWithAuthor(PublicationAuthorLinkPublic):
    author: "Author"

class PublicationTopicLinkBase(SQLModel):
    publication_id: int | None = Field(default=None, foreign_key="publication.id", primary_key=True, index=True)
    topic_id: int | None = Field(default=None, foreign_key="topic.id", primary_key=True, index=True)
    score: float

class PublicationTopicLink(PublicationTopicLinkBase, table=True):
    publication: "Publication" = Relationship(back_populates="topic_links")
    topic: "Topic" = Relationship(back_populates="publication_links")

class PublicationTopicLinkCreateFullHierarchy(SQLModel):
    topic: "TopicCreateFullHierarchy"
    score: float

class PublicationTopicLinkPublic(PublicationTopicLinkBase):
    pass

class PublicationTopicLinkPublicWithTopic(PublicationTopicLinkPublic):
    topic: "Topic"

class PublicationMedicalGuidelineLink(SQLModel, table=True):
    publication_id: int | None = Field(default=None, foreign_key="publication.id", primary_key=True)
    medical_guideline_id: int | None = Field(default=None, foreign_key="medicalguideline.id", primary_key=True)

class InstitutionNUMPartnerLink(SQLModel, table=True):
    institution_id: int | None = Field(default=None, foreign_key="institution.id", primary_key=True)
    num_partner_id: int | None = Field(default=None, foreign_key="numpartner.id", primary_key=True)

class PublicationBase(SQLModel):
    openalex_id: str | None = Field(default=None, index=True, unique=True)
    year: int | None = Field(default=None, index=True)
    date: datetime.date | None = Field(default=None)
    title: str = Field(index=True)
    doi: str | None = Field(index=True, default=None, unique=True)
    type: str | None = Field(default=None)
    citations_count: int | None = Field(default=None)
    openalex_cited_by_api_url: str | None = Field(default=None)
    source_id: int | None = Field(default=None, foreign_key="source.id")


class Publication(PublicationBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    author_links: list["PublicationAuthorLink"] = Relationship(back_populates="publication")
    source: "Source" = Relationship(back_populates="publications")
    topic_links: list["PublicationTopicLink"] = Relationship(back_populates="publication")
    grants: list["Grant"] = Relationship(back_populates="publication")
    medical_guideline_citations: list["MedicalGuideline"] = Relationship(back_populates="num_publications", link_model=PublicationMedicalGuidelineLink)

class PublicationCreate(PublicationBase):
    pass

class PublicationCreateFull(PublicationCreate):
    authors: list["PublicationAuthorLinkCreate"]
    source: "SourceCreate | None"
    topics: list["PublicationTopicLinkCreateFullHierarchy"]
    grants: list["GrantCreateWithFunder"]

class PublicationAuthorLinkCreate(SQLModel):
    author: "AuthorCreate"
    raw_affiliations: list[str]
    author_position: str
    institutions: list["InstitutionCreate"]

class PublicationPublic(PublicationBase):
    id: int

class PublicationPublicFull(PublicationPublic):
    author_links: list["PublicationAuthorLinkPublicWithAuthor"] = []
    source: "SourcePublic | None" = None
    topic_links: list["PublicationTopicLinkPublicWithTopic"] = []
    grants: list["GrantPublic"] = []

class AuthorBase(SQLModel):
    display_name: str
    orcid: str | None = Field(default=None, index=True, unique=True)
    openalex_id: str | None = Field(default=None, index=True, unique=True)


class Author(AuthorBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    publication_links: list["PublicationAuthorLink"] = Relationship(back_populates="author")

class AuthorCreate(AuthorBase):
    pass

class AuthorPublic(AuthorBase):
    id: int

class AuthorPublicWithPublications(AuthorPublic):
    publications: list["PublicationPublic"] = []

class AuthorPublicWithPublicationLinks(AuthorPublic):
    publication_links: list["PublicationAutorLinkPublicWithAffiliations"] = []

class AuthorPublicNetwork(AuthorPublic):
    publication_count: int
    primary_subfield_id: int | None
    primary_subfield_name: str | None

class InstitutionBase(SQLModel):
    openalex_id: str | None = Field(default=None, index=True, unique=True)
    display_name: str

class Institution(InstitutionBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    affiliated_num_partners: list["NUMPartner"] = Relationship(back_populates="affiliated_institutions", link_model=InstitutionNUMPartnerLink)
    author_publications_links: list["PublicationAuthorLink"] = Relationship(back_populates="author_affiliations", link_model=AuthorPublicationInstitutionLink)

class InstitutionCreate(InstitutionBase):
    pass

class InstitutionPublic(InstitutionBase):
    id: int

class InstitutionPublicWithCounts(InstitutionPublic):
    publication_count: int
    author_count: int

class InstitutionPublicFull(InstitutionPublic):
    author_publications_links: list["PublicationAuthorLinkPublic"]

class SourceBase(SQLModel):
    openalex_id: str | None = Field(default=None, index=True, unique=True)
    display_name: str
    type: str | None = Field(default=None)
    issn_l: str | None = Field(default=None, index=True, unique=True)
    impact_factor: float | None = Field(default=None)
    h_index: int | None = Field(default=None)
    i10_index: int | None = Field(default=None)

class Source(SourceBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    publications: list["Publication"] = Relationship(back_populates="source")

class SourceCreate(SourceBase):
    pass

class SourcePublic(SourceBase):
    id: int

class SourcePublicWithCount(SourcePublic):
    publication_count: int

class TopicBaseInterface(SQLModel):
    openalex_id: str | None = Field(default=None, index=True, unique=True)
    display_name: str
    description: str

class TopicBase(TopicBaseInterface):
    subfield_id: int | None = Field(default=None, foreign_key="subfield.id")

class Topic(TopicBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    subfield: "Subfield" = Relationship(back_populates="topics")
    publication_links: list["PublicationTopicLink"] = Relationship(back_populates="topic")


class TopicCreate(TopicBase):
    pass

class TopicCreateFullHierarchy(TopicCreate):
    subfield: "SubfieldCreateFullHierarchy | None"

class TopicPublic(TopicBase):
    id: int

class TopicPublicWithCount(TopicPublic):
    publication_count: int

class SubfieldBase(TopicBaseInterface):
    topicfield_id: int | None = Field(default=None, foreign_key="topicfield.id")

class Subfield(SubfieldBase, table=True):
    id: int | None = Field(default=None, primary_key=True) 
    
    topics: Mapped[list["Topic"]] = Relationship(back_populates="subfield") #Mapped is needed to use selectinload without typing errors
    topicfield: "TopicField" = Relationship(back_populates="subfields") 
    
class SubfieldCreate(SubfieldBase):
    pass

class SubfieldCreateFullHierarchy(SubfieldCreate):
    topicfield: "TopicFieldCreateFullHierarchy | None"

class SubfieldPublic(SubfieldBase):
    id: int

class SubfieldPublicWithCount(SubfieldPublic):
    publication_count: int

#cant name the model field, as field is a function
class TopicFieldBase(TopicBaseInterface):
    domain_id: int | None = Field(default=None, foreign_key="domain.id")

class TopicField(TopicFieldBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    subfields: Mapped[list["Subfield"]] = Relationship(back_populates="topicfield")
    domain: "Domain" = Relationship(back_populates="topicfields")

class TopicFieldCreate(TopicFieldBase):
    pass

class TopicFieldCreateFullHierarchy(TopicFieldCreate):
    domain: "DomainCreate | None"

class TopicFieldPublic(TopicFieldBase):
    id: int

class TopicFieldPublicWithCount(TopicFieldPublic):
    publication_count: int

class DomainBase(TopicBaseInterface):
    pass

class Domain(DomainBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    topicfields: Mapped[list["TopicField"]] = Relationship(back_populates="domain")

class DomainCreate(DomainBase):
    pass

class DomainPublic(DomainBase):
    id: int

class DomainPublicWithCount(DomainPublic):
    publication_count: int

class SubfieldPublicWithCountFullHierarchy(SubfieldPublicWithCount):
    topics: list["TopicPublicWithCount"] = []

class TopicFieldPublicWithCountFullHierarchy(TopicFieldPublicWithCount):
    subfields: list["SubfieldPublicWithCountFullHierarchy"] = []

class DomainPublicWithCountFullHierarchy(DomainPublicWithCount):
    fields: list["TopicFieldPublicWithCountFullHierarchy"] = []

class FunderBase(SQLModel):
    openalex_id: str | None = Field(default=None, unique=True)
    doi: str | None = Field(default=None, unique=True)
    display_name: str

class Funder(FunderBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    
    grants: list["Grant"] = Relationship(back_populates="funder")

class FunderCreate(FunderBase):
    pass

class GrantBase(SQLModel):
    award_id: str | None
    funder_id: int | None = Field(default=None, foreign_key='funder.id')
    publication_id: int | None = Field(default=None, foreign_key='publication.id')

class Grant(GrantBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    funder: "Funder" = Relationship(back_populates="grants")
    publication: "Publication" = Relationship(back_populates="grants")

class GrantCreateWithFunder(GrantBase):
    funder: "FunderCreate"

class GrantPublic(GrantBase):
    id: int

# --- Mock Models ---
class ProjectNUMPartnerLink(SQLModel, table=True):
    project_id: int | None = Field(default=None, foreign_key="project.id", primary_key=True)
    num_partner_id: int | None = Field(default=None, foreign_key="numpartner.id", primary_key=True)

class NUMPartnerMembershipBase(SQLModel):
    user_id: int = Field(default=None, foreign_key="user.id", primary_key=True)
    num_partner_id: int = Field(default=None, foreign_key="numpartner.id", primary_key=True)
    start_date: datetime.date
    end_date: datetime.date | None

class NUMPartnerMembership(NUMPartnerMembershipBase, table=True):
    user: "User" = Relationship(back_populates="affiliations")
    num_partner: "NUMPartner" = Relationship(back_populates="memberships")

class NUMPartnerMembershipCreate(NUMPartnerMembershipBase):
    pass

class NUMPartnerMembershipPublic(NUMPartnerMembershipBase):
    pass

class ProjectMembershipBase(SQLModel):
    user_id: int = Field(default=None, foreign_key="user.id", primary_key=True)
    project_id: int = Field(default=None, foreign_key="project.id", primary_key=True)
    start_date: datetime.date
    end_date: datetime.date | None

class ProjectMembership(ProjectMembershipBase, table=True):
    user: "User" = Relationship(back_populates="projects")
    project: "Project" = Relationship(back_populates="memberships")

class ProjectMembershipCreate(ProjectMembershipBase):
    pass

class ProjectMembershipPublic(ProjectMembershipBase):
    pass

class SupportRequestBase(SQLModel):
    external_id: str = Field(unique=True, index=True)
    timestamp_utc: datetime.datetime
    tags: list[str] = Field(sa_column=Column(JSON))

class SupportRequest(SupportRequestBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    statuses: list["SupportRequestStatus"] = Relationship(back_populates="support_request")
    feedback: "SupportRequestFeedback" = Relationship(back_populates="support_request", sa_relationship_kwargs={'uselist': False})

class SupportRequestCreate(SupportRequestBase):
    pass

class SupportRequestPublic(SupportRequestBase):
    id: int

class SupportRequestStatusBase(SQLModel):
    timestamp_utc: datetime.datetime
    status: str
    is_closing: bool 
    support_request_id: int = Field(default=None, foreign_key="supportrequest.id", nullable=False)

class SupportRequestStatus(SupportRequestStatusBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    
    support_request: "SupportRequest" = Relationship(back_populates="statuses")

class SupportRequestStatusCreate(SupportRequestStatusBase):
    pass

class SupportRequestStatusPublic(SupportRequestStatusBase):
    id: int

class SupportRequestFeedbackBase(SQLModel):
    support_request_id: int = Field(default=None, foreign_key="supportrequest.id", nullable=False)
    rating: int = Field(sa_column_args=(CheckConstraint("rating>0"), CheckConstraint("rating<=5")))

class SupportRequestFeedback(SupportRequestFeedbackBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    support_request: "SupportRequest" = Relationship(back_populates="feedback")

class SupportRequestFeedbackCreate(SupportRequestFeedbackBase):
    pass

class SupportRequestFeedbackPublic(SupportRequestFeedbackBase):
    id: int

class DataUsageRequestBase(SQLModel):
    external_request_id: str = Field(index=True, unique=True, min_length=1)
    applicant_id: int = Field(default=None, foreign_key="user.id", nullable=False)
    project_id: int | None = Field(default=None, foreign_key="project.id")

class DataUsageRequest(DataUsageRequestBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    applicant: "User" = Relationship(back_populates="data_usage_requests")
    project: "Project" = Relationship(back_populates="data_usage_requests")
    statuses: list["DataUsageRequestStatus"] = Relationship(back_populates="request")

class DataUsageRequestCreate(DataUsageRequestBase):
    pass

class DataUsageRequestPublic(DataUsageRequestBase):
    id: int

class DataUsageRequestPublicWithStatuses(DataUsageRequestPublic):
    statuses: list["DataUsageReqeuestStatusPublicWithResponses"] = []

class DataUsageRequestStatusBase(SQLModel):
    request_id: int = Field(default=None, foreign_key="datausagerequest.id", nullable=False)
    timestamp_utc: datetime.datetime
    type: DataUsageRequestType = Field(sa_column=Column(Enum(DataUsageRequestType, values_callable=get_enum_values)))

class DataUsageRequestStatus(DataUsageRequestStatusBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    request: "DataUsageRequest" = Relationship(back_populates="statuses")
    responses: list["DataUsageResponse"] = Relationship(back_populates="request_status")

    __table_args__ = (
        UniqueConstraint("timestamp_utc", "request_id", name="uq_timestamp_request"),
    )

class DataUsageRequestStatusCreate(DataUsageRequestStatusBase):
    pass

class DataUsageRequestStatusPublic(DataUsageRequestStatusBase):
    id: int

class DataUsageReqeuestStatusPublicWithResponses(DataUsageRequestStatusPublic):
    responses: list["DataUsageResponsePublic"]

class DataUsageResponseBase(SQLModel):
    timestamp_utc: datetime.datetime
    approved: bool
    data_integration_center_id: int | None = Field(default=None, foreign_key="dataintegrationcenter.id")
    #num_partner_id: int | None = Field(default=None, foreign_key="numpartner.id")
    request_status_id: int = Field(default=None, foreign_key="datausagerequeststatus.id", nullable=False)

class DataUsageResponse(DataUsageResponseBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    data_integration_center: "DataIntegrationCenter" = Relationship(back_populates="data_usage_responses")
    #num_partner: "NUMPartner" = Relationship(back_populates="data_usage_responses")
    request_status: "DataUsageRequestStatus" = Relationship(back_populates="responses")

    __table_args__ = (
        UniqueConstraint("request_status_id", "data_integration_center_id", name="uq_request_dataintegrationcenter"),
    )

class DataUsageResponseCreate(DataUsageResponseBase):
    pass

class DataUsageResponsePublic(DataUsageResponseBase):
    id: int

class DataDepositRequestBase(SQLModel):
    timestamp_utc: datetime.datetime #unique constraint depositor and timestamp
    project_id: int | None = Field(default=None, foreign_key="project.id")
    depositor_id: int = Field(default=None, foreign_key="user.id", nullable=False)

class DataDepositRequest(DataDepositRequestBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    depositor: "User" = Relationship(back_populates="data_deposit_requests")
    project: "Project" = Relationship(back_populates="data_deposit_requests")
    response: "DataDepositResponse" = Relationship(back_populates="deposit_request")

    __table_args__ = (
        UniqueConstraint("timestamp_utc", "depositor_id", name="uq_timestamp_depositor"),
    )

class DataDepositRequestCreate(DataDepositRequestBase):
    pass

class DataDepositRequestPublic(DataDepositRequestBase):
    id: int


class DataDepositResponseBase(SQLModel):
    timestamp_utc: datetime.datetime
    deposit_request_id: int = Field(default=None, foreign_key="datadepositrequest.id", nullable=False)
    approved: bool

class DataDepositResponse(DataDepositResponseBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    deposit_request: "DataDepositRequest" = Relationship(back_populates="response")

    __table_args__ = (
        UniqueConstraint("timestamp_utc", "deposit_request_id", name="uq_timestamp_deposit"),
    )

class DataDepositReponseCreate(DataDepositResponseBase):
    pass

class DataDepositReponsePublic(DataDepositResponseBase):
    id: int

class ProjectBase(SQLModel):
    start_date: datetime.datetime
    end_date: datetime.datetime | None = Field(default=None)
    title: str
    subject: str
    keywords: list[str] = Field(sa_column=Column(JSON))

class Project(ProjectBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    num_partner: list["NUMPartner"] = Relationship(back_populates="projects", link_model=ProjectNUMPartnerLink)
    memberships: list["ProjectMembership"] = Relationship(back_populates="project")
    data_usage_requests: list["DataUsageRequest"] = Relationship(back_populates="project")
    data_deposit_requests: list["DataDepositRequest"] = Relationship(back_populates="project")

class ProjectCreate(ProjectBase):
    pass

class ProjectCreateWithNUMPartners(ProjectCreate):
    num_partner: list["NUMPartnerCreate"] = []

class ProjectPublic(ProjectBase):
    id: int

class ProjectPublicWithNUMPartners(ProjectPublic):
    num_partner: list["NUMPartnerPublic"] = []

class ProjectPublicFull(ProjectPublic):
    num_partner: list["NUMPartnerPublic"] = []
    memberships: list["ProjectMembershipPublic"] = []
    data_usage_requests: list["DataUsageRequestPublic"] = []
    data_deposit_requests: list["DataDepositRequestPublic"] = []

class NUMPartnerBase(SQLModel):
    display_name: str = Field(unique=True, index=True, min_length=2)

class NUMPartner(NUMPartnerBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    affiliated_institutions: list["Institution"] = Relationship(back_populates="affiliated_num_partners", link_model=InstitutionNUMPartnerLink)
    projects: list["Project"] = Relationship(back_populates="num_partner", link_model=ProjectNUMPartnerLink)
    #data_usage_responses: list["DataUsageResponse"] = Relationship(back_populates="num_partner")
    memberships: list["NUMPartnerMembership"] = Relationship(back_populates="num_partner")

class NUMPartnerCreate(NUMPartnerBase):
    pass

class NUMPartnerCreateWithAffiliations(NUMPartnerCreate):
    affiliated_institutions_ids: list[int] = []

class NUMPartnerPublic(NUMPartnerBase):
    id: int

class NUMPartnerPublicWithAffiliations(NUMPartnerPublic):
    affiliated_institutions: list["InstitutionPublic"] = []

class NUMPartnerPublicFull(NUMPartnerPublic):
    affiliated_institutions: list["InstitutionPublic"] = []
    projects: list["ProjectPublic"] = []
    #data_usage_responses: list["DataUsageResponsePublic"] = []
    memberships: list["NUMPartnerMembershipPublic"] = []

class NUMPartnerUpdate(SQLModel):
    display_name: str | None

class NUMPartnerUpdateFull(NUMPartnerUpdate):
    affiliated_institution_ids_add: list[int] = []
    affiliated_institution_ids_remove: list[int] = []

    project_ids_add: list[int] = []
    project_ids_remove: list[int] = []

    #data_usage_response_ids_add: list[int] = []
    #data_usage_response_ids_remove: list[int] = []

    #member_ids_add: list[int] = []
    #member_ids_remove: list[int] = []

class DataIntegrationCenterBase(SQLModel):
    display_name: str = Field(unique=True)
    website_url: str | None = Field(default=None)
    consortium_id: int | None = Field(default=None, foreign_key="consortium.id")

class DataIntegrationCenter(DataIntegrationCenterBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    consortium: "Consortium" = Relationship(back_populates="data_integration_centers")
    data_usage_responses: list["DataUsageResponse"] = Relationship(back_populates="data_integration_center")
    availabilities: list["DICAvailability"] = Relationship(back_populates="data_integration_center")

class DataIntegrationCenterCreate(DataIntegrationCenterBase):
    pass

class DataIntegrationCenterPublic(DataIntegrationCenterBase):
    id: int

class ConsortiumBase(SQLModel):
    display_name: str = Field(unique=True)

class Consortium(ConsortiumBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    data_integration_centers: list["DataIntegrationCenter"] = Relationship(back_populates="consortium")

class ConsortiumCreate(ConsortiumBase):
    pass

class ConsortiumPublic(ConsortiumBase):
    id: int

class UserBase(SQLModel):
    external_id: str = Field(unique=True, index=True)

class User(UserBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    login_logs: list["UserLoginLog"] = Relationship(back_populates="user")
    affiliations: list["NUMPartnerMembership"] = Relationship(back_populates="user")
    projects: list["ProjectMembership"] = Relationship(back_populates="user")
    data_usage_requests: list["DataUsageRequest"] = Relationship(back_populates="applicant")
    data_deposit_requests: list["DataDepositRequest"] = Relationship(back_populates="depositor")

class UserCreate(UserBase):
    pass

class UserPublic(UserBase):
    id: int 

class UserLoginLogBase(SQLModel):
    date: datetime.date = Field()
    user_id: int = Field(default=None, foreign_key="user.id", index=True, nullable=False)

class UserLoginLog(UserLoginLogBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    user: "User" = Relationship(back_populates="login_logs")

    __table_args__ = (
        UniqueConstraint("date", "user_id", name="uq_date_user"),
    )

class UserLoginLogCreate(UserLoginLogBase):
    pass

class UserLoginLogCreateWithExternalID(UserLoginLogCreate):
    external_id: str | None

class UserLoginLogPublic(UserLoginLogBase):
    id: int

class WorkshopBase(SQLModel):
    date: datetime.date
    participant_count: int
    type: WorkshopType = Field(sa_column=Column(Enum(WorkshopType, values_callable=get_enum_values)))

class Workshop(WorkshopBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

class WorkshopCreate(WorkshopBase):
    pass

class WorkshopPublic(WorkshopBase):
    id: int

class PresentationBase(SQLModel):
    date: datetime.date = Field()
    viewer_count: int | None = Field(default=None)
    type: PresentationType = Field(sa_column=Column(Enum(PresentationType, values_callable=get_enum_values)))

class Presentation(PresentationBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

class PresentationCreate(PresentationBase):
    pass

class PresentationPublic(PresentationBase):
    id: int

class MedicalGuidelineBase(SQLModel):
    awmf_register_no: str = Field(unique=True, index=True)
    version: str
    last_edit: datetime.date = Field()
    valid_until: datetime.date = Field()
    level: MedicalGuidelineLevel = Field(sa_column=Column(Enum(MedicalGuidelineLevel, values_callable=get_enum_values)))
    citations_count: int
    
class MedicalGuideline(MedicalGuidelineBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    num_publications: list["Publication"] = Relationship(back_populates="medical_guideline_citations", link_model=PublicationMedicalGuidelineLink)

class MessageCountBase(SQLModel):
    date: datetime.date = Field(unique=True, index=True)
    count: int

class MessageCount(MessageCountBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

class MessageCountCreate(MessageCountBase):
    pass

class MessageCountPublic(MessageCountBase):
    id: int

class MediaResonanceBase(SQLModel):
    date: datetime.date = Field()
    topic: str
    media_type: str
    classification: MediaResonanceClassification = Field(sa_column=Column(Enum(MediaResonanceClassification, values_callable=get_enum_values)))
    confidence_score: float | None

class MediaResonance(MediaResonanceBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

class GovernanceUpdateIncidentLink(SQLModel, table=True):
    incident_id: int | None = Field(default=None, foreign_key="governanceincident.id", primary_key=True)
    update_id: int | None = Field(default=None, foreign_key="governanceupdate.id", primary_key=True)

class GovernanceUpdateBase(SQLModel):
    timestamp_utc: datetime.datetime
    title: str
    description: str

class GovernanceUpdate(GovernanceUpdateBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    incidents: list["GovernanceIncident"] = Relationship(back_populates="reacting_governance_updates", link_model=GovernanceUpdateIncidentLink)

    __table_args__ = (
        UniqueConstraint("timestamp_utc", "title", name="uq_timestamp_title"),
    )

class GovernanceUpdateCreate(GovernanceUpdateBase):
    pass

class GovernanceUpdateCreateWithIncidentLinks(GovernanceUpdateCreate):
    incident_ids: list[int]

class GovernanceUpdatePublic(GovernanceUpdateBase):
    id: int

class GovernanceUpdatePublicWithIncidents(GovernanceUpdatePublic):
    incidents: list["GovernanceIncidentPublic"] = []

class GovernanceIncidentBase(SQLModel):
    timestamp_utc: datetime.datetime
    title: str
    description: str

class GovernanceIncident(GovernanceIncidentBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    reacting_governance_updates: list["GovernanceUpdate"] = Relationship(back_populates="incidents", link_model=GovernanceUpdateIncidentLink)

    __table_args__ = (
        UniqueConstraint("timestamp_utc", "title", name="uq_timestamp_title"),
    )

class GovernanceIncidentCreate(GovernanceIncidentBase):
    pass

class GovernanceIncidentPublic(GovernanceIncidentBase):
    id: int

class GovernanceIncidentPublicWithUpdates(GovernanceIncidentPublic):
    reacting_governance_updates: list["GovernanceUpdatePublic"] = []

class DICAvailabilityBase(SQLModel):
    date: datetime.date
    data_integration_center_id: int = Field(foreign_key="dataintegrationcenter.id", nullable=False)
    available: bool

class DICAvailability(DICAvailabilityBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    
    data_integration_center: "DataIntegrationCenter" = Relationship(back_populates="availabilities")

    __table_args__ = (
        UniqueConstraint("date", "data_integration_center_id", name="uq_date_dic"),
    )

class DICAvailabilityCreate(DICAvailabilityBase):
    pass

class DICAvailabilityPublic(DICAvailabilityBase):
    id: int
