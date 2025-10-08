import asyncio
import logging
import math
import random
import time
import igraph as ig
from typing import Any
import numpy as np

from app.models import AuthorPublicNetwork, Author

logger = logging.getLogger(__name__)

def get_graph_from_edges_and_nodes(edges, authors: list[AuthorPublicNetwork] | list[Author]) -> ig.Graph:
    """Build igraph.Graph from edges and Author objects."""
    nodes = {}
    for author in authors:
        node = {
            "label": author.display_name,
            "orcid": author.orcid,
            "openalex_id": author.openalex_id,
        }
        if isinstance(author, AuthorPublicNetwork):
            node["publication_count"] = author.publication_count
            node["primary_subfield_id"] = author.primary_subfield_id
            node["primary_subfield_name"] = author.primary_subfield_name
        nodes[author.id] = node

    id_to_idx = {id_: idx for idx, id_ in enumerate(nodes.keys())}
    G = ig.Graph(edges=[(id_to_idx[a1], id_to_idx[a2]) for a1, a2, _ in edges], directed=False)
    G.es["weight"] = [w for _, _, w in edges]

    for attr in next(iter(nodes.values())).keys():
        G.vs[attr] = [nodes[k][attr] for k in nodes.keys()]
    G.vs["id"] = list(nodes.keys())

    return G

async def get_graph_layout(G: ig.Graph) -> ig.Graph:
    """Compute a spring (Fruchterman–Reingold) layout asynchronously."""
    layout = await asyncio.to_thread(G.layout_fruchterman_reingold)
    coords = np.array(layout.coords)

    G.vs["x"], G.vs["y"] = coords[:, 0], coords[:, 1]
    return G


def get_graph_json(G: ig.Graph) -> dict[str, Any]:
    """Return node-link JSON format."""
    nodes = [
        {**{k: v for k, v in vertex.attributes().items()}}
        for vertex in G.vs
    ]
    links = [
        {
            "source": int(G.vs[e.source]["id"]),
            "target": int(G.vs[e.target]["id"]),
            "weight": e["weight"],
        }
        for e in G.es
    ]
    return {"nodes": nodes, "links": links}

async def get_network_stats(G: ig.Graph) -> dict[str, float]:
    """Compute key graph statistics asynchronously."""
    if G.vcount() == 0:
        return {"density": 0, "avg_clustering": 0, "transitivity": 0, "diameter": 0}

    start_time = time.time()
    density = G.density()
    density_time = time.time()
    avg_clustering = await asyncio.to_thread(G.transitivity_avglocal_undirected)
    avg_clustering_time = time.time()
    transitivity = await asyncio.to_thread(G.transitivity_undirected)
    transitivity_time = time.time()

    # For disconnected graphs, diameter() may fail; use largest component
    largest = max(G.clusters(), key=len)
    sub = G.induced_subgraph(largest)
    subgraph_time = time.time()
    diameter = await asyncio.to_thread(pseudo_diameter_adaptive, sub)
    diameter_time = time.time()

    logger.error(f"Density: {density_time - start_time}")
    logger.error(f"Avg Clustering: {avg_clustering_time - density_time}")
    logger.error(f"Transitivity: {transitivity_time - avg_clustering_time}")
    logger.error(f"Subgraph: { subgraph_time - transitivity_time }")
    logger.error(f"Diameter: { diameter_time - subgraph_time}")

    return {
        "density": density,
        "avg_clustering": avg_clustering,
        "transitivity": transitivity,
        "diameter": diameter,
    }


def pseudo_diameter(G: ig.Graph, samples: int = 30, seed: int = 42) -> int:
    """Approximate diameter using BFS sampling (pseudo-diameter algorithm)."""
    if G.vcount() == 0:
        return 0

    rng = random.Random(seed)
    vertices = list(range(G.vcount()))
    start_vertices = rng.sample(vertices, min(samples, G.vcount()))
    best_diameter = 0

    for start in start_vertices:
        # Compute shortest paths from 'start'
        dist = G.distances(source=start)[0]
        finite = [d for d in dist if math.isfinite(d)]
        if not finite:
            continue
        farthest = max(finite)
        best_diameter = max(best_diameter, farthest)

        # Optional: run again from farthest node to refine
        farthest_idx = dist.index(farthest)
        dist2 = G.distances(source=farthest_idx)[0]
        finite2 = [d for d in dist2 if math.isfinite(d)]
        if finite2:
            best_diameter = max(best_diameter, max(finite2))

    return int(best_diameter)

def pseudo_diameter_adaptive(G, base_samples=10, refine_samples=10):
    diam = pseudo_diameter(G, samples=base_samples)
    # re-sample from nodes near previous farthest distance
    fringe_nodes = [v.index for v in G.vs if G.degree(v) == 1]
    if len(fringe_nodes) > 0:
        extra = pseudo_diameter(G, samples=min(refine_samples, len(fringe_nodes)))
        diam = max(diam, extra)
    return diam