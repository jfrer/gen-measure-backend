import asyncio
import igraph as ig
from typing import Any
import numpy as np

from app.models import AuthorPublicNetwork, Author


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
    coords = coords / coords.std(axis=0) * 100

    G.vs["x"], G.vs["y"] = coords[:, 0], coords[:, 1]
    #G.vs["x"] = [float(x) for x, _ in coords]
    #G.vs["y"] = [float(y) for _, y in coords]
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

    density = G.density()
    avg_clustering = await asyncio.to_thread(G.transitivity_avglocal_undirected)
    transitivity = await asyncio.to_thread(G.transitivity_undirected)

    # For disconnected graphs, diameter() may fail; use largest component
    largest = max(G.clusters(), key=len)
    sub = G.induced_subgraph(largest)
    diameter = await asyncio.to_thread(sub.diameter)

    return {
        "density": density,
        "avg_clustering": avg_clustering,
        "transitivity": transitivity,
        "diameter": diameter,
    }
