import datetime
from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped
from sqlmodel import JSON, Column, SQLModel, Field, Relationship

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