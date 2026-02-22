"""
Network Graph tab — interactive graph visualization and centrality metrics.

Displays:
- Interactive network graph via dash-cytoscape (top 100 nodes by degree)
- Degree distribution histogram
- Louvain community sizes table
- Top 20 IPs by PageRank table
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import networkx as nx
import plotly.express as px
from dash import Input, Output, dcc, dash_table, html
import dash_bootstrap_components as dbc
import dash_cytoscape as cyto

import config
from utils import COLORS

if TYPE_CHECKING:
    from dash import Dash
    from data import DataStore


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_graph(edges_df) -> nx.DiGraph:
    """Build a NetworkX directed graph from the edges DataFrame.

    Edges are aggregated by (src_ip, dst_ip, protocol) with weight =
    sum(flow_count) and total_bytes = sum(total_bytes).
    """
    g = nx.DiGraph()
    if edges_df.empty:
        return g

    agg = (
        edges_df.groupby(["src_ip", "dst_ip", "protocol"], as_index=False)
        .agg(weight=("flow_count", "sum"), total_bytes=("total_bytes", "sum"),
             num_flows=("edge_id", "count"))
    )
    for _, row in agg.iterrows():
        g.add_edge(
            row["src_ip"], row["dst_ip"],
            protocol=row["protocol"],
            weight=row["weight"],
            total_bytes=row["total_bytes"],
            num_flows=row["num_flows"],
        )
    return g


def _top_nodes_by_degree(g: nx.DiGraph, max_nodes: int) -> list:
    """Return node IDs of the top *max_nodes* nodes by total degree."""
    if len(g) <= max_nodes:
        return list(g.nodes())
    degree = dict(g.degree())
    return sorted(degree, key=degree.get, reverse=True)[:max_nodes]


def _community_detection(g: nx.DiGraph):
    """Run Louvain community detection.  Returns {node: community_id} or {}."""
    if len(g) < config.LOUVAIN_MIN_NODES:
        return {}
    try:
        undirected = g.to_undirected()
        communities = nx.community.louvain_communities(undirected, seed=42)
        mapping = {}
        for cid, members in enumerate(communities):
            for node in members:
                mapping[node] = cid
        return mapping
    except Exception:
        return {}


# Community colour palette (10 colours, cycle for more).
_COMMUNITY_COLORS = [
    "#e6194b", "#3cb44b", "#ffe119", "#4363d8", "#f58231",
    "#911eb4", "#42d4f4", "#f032e6", "#bfef45", "#fabed4",
]


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def layout():
    """Return the Network Graph tab layout."""
    return html.Div([
        html.H4("Network Graph", className="tab-title"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Interactive Network Graph"),
                html.Div(id="netgraph-cytoscape-container"),
            ]), className="chart-card"), md=12),
        ], className="mb-4"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Degree Distribution"),
                html.Div(id="netgraph-degree-chart"),
            ]), className="chart-card"), md=4),
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Community Sizes"),
                html.Div(id="netgraph-community-table"),
            ]), className="chart-card"), md=4),
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Top 20 IPs by PageRank"),
                html.Div(id="netgraph-pagerank-table"),
            ]), className="chart-card"), md=4),
        ]),
    ])


# ---------------------------------------------------------------------------
# Callbacks
# ---------------------------------------------------------------------------

def register_callbacks(app: "Dash", data_store: "DataStore") -> None:
    """Wire up Network Graph tab callbacks."""

    @app.callback(
        [
            Output("netgraph-cytoscape-container", "children"),
            Output("netgraph-degree-chart", "children"),
            Output("netgraph-community-table", "children"),
            Output("netgraph-pagerank-table", "children"),
        ],
        Input("refresh-trigger", "data"),
    )
    def update_network_graph(_trigger):
        edges = data_store.edges_df
        if edges.empty:
            empty = html.P("No data available", className="text-muted")
            return empty, empty, empty, empty

        # Build graph and prune to top nodes
        g = _build_graph(edges)
        if len(g) == 0:
            empty = html.P("No graph data", className="text-muted")
            return empty, empty, empty, empty

        top_ids = _top_nodes_by_degree(g, config.GRAPH_MAX_NODES)
        sg = g.subgraph(top_ids).copy()

        # Community detection
        communities = _community_detection(sg)

        # PageRank
        try:
            pagerank = nx.pagerank(sg, weight="weight")
        except Exception:
            pagerank = {n: 0 for n in sg.nodes()}

        # Node strength for sizing
        strength = dict(sg.degree(weight="weight"))
        max_strength = max(strength.values()) if strength else 1

        # -- Cytoscape elements ---------------------------------------------
        elements = []
        for node in sg.nodes():
            size = 10 + 40 * (strength.get(node, 0) / max_strength)
            cid = communities.get(node, 0)
            color = _COMMUNITY_COLORS[cid % len(_COMMUNITY_COLORS)]
            elements.append({
                "data": {
                    "id": node,
                    "label": node,
                    "size": size,
                    "color": color,
                    "community": cid,
                    "pagerank": f"{pagerank.get(node, 0):.6f}",
                },
            })
        for u, v, d in sg.edges(data=True):
            elements.append({
                "data": {
                    "source": u,
                    "target": v,
                    "label": f"{d.get('protocol', '')} — {d.get('weight', 0):,} pkts",
                    "weight": d.get("weight", 1),
                },
            })

        cyto_graph = cyto.Cytoscape(
            id="network-cytoscape",
            elements=elements,
            layout={"name": "cose", "animate": False, "nodeRepulsion": 8000},
            style={"width": "100%", "height": "500px",
                   "backgroundColor": COLORS["card_bg"]},
            stylesheet=[
                {
                    "selector": "node",
                    "style": {
                        "width": "data(size)",
                        "height": "data(size)",
                        "background-color": "data(color)",
                        "label": "data(label)",
                        "font-size": "8px",
                        "color": COLORS["light"],
                        "text-valign": "bottom",
                        "text-halign": "center",
                    },
                },
                {
                    "selector": "edge",
                    "style": {
                        "width": 1,
                        "line-color": "#555",
                        "target-arrow-color": "#555",
                        "target-arrow-shape": "triangle",
                        "curve-style": "bezier",
                        "opacity": 0.6,
                    },
                },
                {
                    "selector": ":selected",
                    "style": {
                        "border-width": 3,
                        "border-color": COLORS["warning"],
                    },
                },
            ],
        )

        # -- Degree distribution --------------------------------------------
        degrees = [d for _, d in sg.degree()]
        fig_deg = px.histogram(
            x=degrees, nbins=config.DEGREE_BINS,
            labels={"x": "Degree", "y": "Count"},
            color_discrete_sequence=[COLORS["info"]],
        )
        fig_deg.update_layout(
            template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=10, r=10, t=10, b=10), height=300,
            showlegend=False,
        )

        # -- Community sizes ------------------------------------------------
        if communities:
            from collections import Counter
            counts = Counter(communities.values())
            comm_data = [{"Community": k, "Members": v}
                         for k, v in sorted(counts.items())]
        else:
            comm_data = [{"Community": "-", "Members": len(sg)}]
        comm_table = dash_table.DataTable(
            columns=[{"name": "Community", "id": "Community"},
                     {"name": "Members", "id": "Members"}],
            data=comm_data,
            style_table={"overflowX": "auto"},
            style_header={"backgroundColor": COLORS["dark"], "color": COLORS["light"],
                          "fontWeight": "bold"},
            style_cell={"backgroundColor": COLORS["card_bg"], "color": COLORS["light"],
                        "border": "1px solid #2c3e50", "padding": "8px"},
            page_size=10,
        )

        # -- PageRank table -------------------------------------------------
        import pandas as pd
        betweenness = nx.betweenness_centrality(sg, weight="weight", normalized=True)
        in_deg = dict(sg.in_degree())
        out_deg = dict(sg.out_degree())
        pr_rows = []
        for node in sg.nodes():
            pr_rows.append({
                "IP": node,
                "PageRank": round(pagerank.get(node, 0), 6),
                "Degree": sg.degree(node),
                "In": in_deg.get(node, 0),
                "Out": out_deg.get(node, 0),
                "Strength": strength.get(node, 0),
                "Betweenness": round(betweenness.get(node, 0), 6),
            })
        pr_df = pd.DataFrame(pr_rows).nlargest(config.TOP_N, "PageRank")
        pr_table = dash_table.DataTable(
            columns=[{"name": c, "id": c} for c in pr_df.columns],
            data=pr_df.to_dict("records"),
            style_table={"overflowX": "auto"},
            style_header={"backgroundColor": COLORS["dark"], "color": COLORS["light"],
                          "fontWeight": "bold"},
            style_cell={"backgroundColor": COLORS["card_bg"], "color": COLORS["light"],
                        "border": "1px solid #2c3e50", "padding": "8px",
                        "fontSize": "12px"},
            page_size=10,
        )

        return (
            cyto_graph,
            dcc.Graph(figure=fig_deg, config={"displayModeBar": False}),
            comm_table,
            pr_table,
        )
