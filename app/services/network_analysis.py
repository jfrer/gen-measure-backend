import asyncio
import itertools
from collections import defaultdict
from typing import cast
import networkx as nx
from networkx.classes.reportviews import DegreeView
from networkx.readwrite import json_graph
import math

from app.models import AuthorPublicNetwork, Publication, Author

def get_graph(publications: list[Publication], label_nodes=True) -> nx.Graph:
    G = nx.Graph()
    edge_weights = defaultdict(int)
    nodes = {}
    for publication in publications:
        authors = [link.author for link in publication.author_links]
        if label_nodes:
            for author in authors:
                nodes[author.id] = {
                    "label": author.display_name,
                    "orcid": author.orcid,
                    "openalex_id": author.openalex_id
                }
        for author_1, author_2 in itertools.combinations(authors, 2):
            edge_weights[(author_1.id, author_2.id)] +=1
    for node_id, attrs in nodes.items():
        G.add_node(str(node_id), **attrs)
    for (author_1_id, author_2_id), weight in edge_weights.items():
        G.add_edge(str(author_1_id), str(author_2_id), weight=weight)
    return G

def get_graph_from_edges_and_nodes(edges, authors: list[AuthorPublicNetwork] | list[Author]) -> nx.Graph:
    G = nx.Graph()
    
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
        G.add_node(str(author.id), **node)

    for a1, a2, weight in edges:
        G.add_edge(str(a1), str(a2), weight = weight)
    return G

async def get_graph_layout(G: nx.Graph):
    pos = await asyncio.to_thread(nx.spring_layout, G, k=(2 * (1/math.sqrt(G.number_of_nodes()))), seed=42, gravity=0.8)
    for n, (x, y) in pos.items():
        G.nodes[n]["x"] = float(x)
        G.nodes[n]["y"] = float(y)
    return G

def get_cytoscape_json(G: nx.Graph):
    return nx.cytoscape_data(G)

def get_graph_json(G: nx.Graph):
    return json_graph.node_link_data(G, edges="links")

async def get_network_stats(G: nx.Graph):
    num_nodes = G.number_of_nodes()
    largest_connected_subgraph = G.subgraph(max(nx.connected_components(G), key=len)) if (num_nodes > 1) else None
    density = nx.density(G) if num_nodes > 0 else 0
    avg_clustering = nx.approximation.average_clustering(G, trials=1000) if num_nodes > 0 else 0
    transitivity = await asyncio.to_thread(faster_transitivity, G) if num_nodes > 0 else 0
    diameter = nx.approximation.diameter(largest_connected_subgraph) if largest_connected_subgraph else 0
    return {
        "density": density,
        "avg_clustering": avg_clustering,
        "transitivity": transitivity, 
        "diameter": diameter, 
    }

def faster_transitivity(G: nx.Graph) -> float:
    triangle_dict = nx.triangles(G)
    assert isinstance(triangle_dict, dict)

    triangles = sum(triangle_dict.values()) // 3 # each triangle is counted 3 times
    
    degree_view = cast(DegreeView, G.degree)
    triplets = sum(deg * (deg - 1) for n, deg in degree_view) // 2
    transitivity = (3 * triangles) / triplets if triplets > 0 else 0
    return transitivity