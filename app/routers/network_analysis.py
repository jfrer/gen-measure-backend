import logging
import time
from typing import Annotated
from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import and_
from sqlmodel import Session, col, select

from app.database import get_db_session
from app.models import Author, AuthorPublicNetwork
from app.schemas import DomainQueryParams, YearQueryParams
from app.services.helper import get_domain_filter_with_joins, get_graph_authors_stmt, get_graph_edges_stmt, get_publication_year_filter
from app.services.network_analysis import get_graph_from_edges_and_nodes, get_graph_json, get_graph_layout, get_network_stats


router = APIRouter(
    prefix="/network-analysis",
    tags=["network-analysis"]
)

logger = logging.getLogger(__name__)

@router.get("/stats", response_class=JSONResponse, tags=["dashboard"])
async def get_network_analysis_statistics(
    *, 
    session: Session = Depends(get_db_session), 
    year_query: Annotated[YearQueryParams, Depends()],
    domain_query: Annotated[DomainQueryParams, Depends()],
):
    start_time = time.time()

    filter = get_publication_year_filter(year_query)
    
    domain_joins, domain_filter = get_domain_filter_with_joins(domain_query)
    if domain_filter is not None:
        filter = and_(filter, domain_filter)    
    else:
        domain_joins = []

    edge_stmt = get_graph_edges_stmt(filter, domain_joins)
    edges = session.exec(edge_stmt).all()
    
    author_ids = set()
    for a1, a2, _ in edges:
        author_ids.add(a1)
        author_ids.add(a2)
    
    author_stmt = select(Author).where(col(Author.id).in_(author_ids))
    authors = session.exec(author_stmt).all()

    db_time = time.time()

    graph = get_graph_from_edges_and_nodes(edges, list(authors))

    graph_time = time.time()
    #density, average clustering, overall clustering, diameter
    stats = await get_network_stats(graph)
    stats_time = time.time()
    logger.error(f"DB: {db_time - start_time}")
    logger.error(f"Graph: {graph_time - db_time}")
    logger.error(f"Stats: {stats_time - graph_time}")
    return stats

@router.get("/graph", response_class=JSONResponse, tags=["dashboard"])
async def get_network_analysis_graph(
    *, 
    session: Session = Depends(get_db_session),
    year_query: Annotated[YearQueryParams, Depends()],
    domain_query: Annotated[DomainQueryParams, Depends()]
):
    start_time = time.time()

    filter = get_publication_year_filter(year_query)
    
    domain_joins, domain_filter = get_domain_filter_with_joins(domain_query)
    if domain_filter is not None:
        filter = and_(filter, domain_filter)    
    else:
        domain_joins = []
    edge_stmt = get_graph_edges_stmt(filter, domain_joins)
    edges = session.exec(edge_stmt).all()

    author_ids = set[int]()
    for a1, a2, _ in edges:
        author_ids.add(a1)
        author_ids.add(a2)
    
    author_stmt = get_graph_authors_stmt(author_ids)
    author_results = session.exec(author_stmt).all()

    authors = [
        AuthorPublicNetwork(
            **author.model_dump(),
            publication_count=pub_count,
            primary_subfield_id=primary_subfield_id,
            primary_subfield_name=primary_subfield_name,
        ) for author, pub_count, primary_subfield_id, primary_subfield_name in author_results
    ]
    db_time = time.time()

    graph = get_graph_from_edges_and_nodes(edges, list(authors))

    graph_time = time.time()
    
    graph = await get_graph_layout(graph)

    layout_time = time.time()
    
    json = get_graph_json(graph)

    json_time = time.time()
    logger.error(f"DB: {db_time - start_time}")
    logger.error(f"Graph: {graph_time - db_time}")
    logger.error(f"Layout: {layout_time - graph_time}")
    logger.error(f"JSON: {json_time - layout_time}")
    return json