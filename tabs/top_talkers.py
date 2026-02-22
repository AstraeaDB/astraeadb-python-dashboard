"""
Top Talkers tab — identifies the busiest sources and conversations.

Displays:
- Top 20 source IPs by packet count (horizontal bar)
- Top 20 source IPs by bytes sent (horizontal bar)
- Busiest IP-pair conversations table
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import plotly.express as px
from dash import Input, Output, dcc, dash_table, html
import dash_bootstrap_components as dbc

import config
from utils import COLORS, format_bytes

if TYPE_CHECKING:
    from dash import Dash
    from data import DataStore


def layout():
    """Return the Top Talkers tab layout."""
    return html.Div([
        html.H4("Top Talkers", className="tab-title"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Top 20 Source IPs by Packet Count"),
                html.Div(id="talkers-packets-chart"),
            ]), className="chart-card"), md=6),
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Top 20 Source IPs by Bytes Sent"),
                html.Div(id="talkers-bytes-chart"),
            ]), className="chart-card"), md=6),
        ], className="mb-4"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Busiest IP-Pair Conversations"),
                html.Div(id="talkers-pairs-table"),
            ]), className="chart-card"), md=12),
        ]),
    ])


def register_callbacks(app: "Dash", data_store: "DataStore") -> None:
    """Wire up Top Talkers callbacks."""

    @app.callback(
        [
            Output("talkers-packets-chart", "children"),
            Output("talkers-bytes-chart", "children"),
            Output("talkers-pairs-table", "children"),
        ],
        Input("refresh-trigger", "data"),
    )
    def update_top_talkers(_trigger):
        edges = data_store.edges_df
        if edges.empty:
            empty = html.P("No data available", className="text-muted")
            return empty, empty, empty

        n = config.TOP_N

        # -- Top sources by packets -----------------------------------------
        by_pkts = (
            edges.groupby("src_ip", as_index=False)["flow_count"]
            .sum()
            .nlargest(n, "flow_count")
            .sort_values("flow_count", ascending=True)
        )
        fig_pkts = px.bar(
            by_pkts, x="flow_count", y="src_ip", orientation="h",
            labels={"flow_count": "Packet Count", "src_ip": "Source IP"},
            color_discrete_sequence=[COLORS["primary"]],
        )
        fig_pkts.update_layout(
            template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=10, r=10, t=10, b=10), height=450,
        )

        # -- Top sources by bytes -------------------------------------------
        by_bytes = (
            edges.groupby("src_ip", as_index=False)["total_bytes"]
            .sum()
            .nlargest(n, "total_bytes")
            .sort_values("total_bytes", ascending=True)
        )
        fig_bytes = px.bar(
            by_bytes, x="total_bytes", y="src_ip", orientation="h",
            labels={"total_bytes": "Bytes Sent", "src_ip": "Source IP"},
            color_discrete_sequence=[COLORS["success"]],
        )
        fig_bytes.update_layout(
            template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=10, r=10, t=10, b=10), height=450,
        )

        # -- Busiest pairs --------------------------------------------------
        pairs = (
            edges.groupby(["src_ip", "dst_ip"], as_index=False)
            .agg(packets=("flow_count", "sum"),
                 total_bytes=("total_bytes", "sum"),
                 flows=("edge_id", "count"))
            .nlargest(n, "packets")
        )
        pairs["bytes_fmt"] = pairs["total_bytes"].apply(format_bytes)
        table = dash_table.DataTable(
            columns=[
                {"name": "Source IP", "id": "src_ip"},
                {"name": "Destination IP", "id": "dst_ip"},
                {"name": "Packets", "id": "packets", "type": "numeric",
                 "format": {"specifier": ","}},
                {"name": "Bytes", "id": "bytes_fmt"},
                {"name": "Flows", "id": "flows", "type": "numeric",
                 "format": {"specifier": ","}},
            ],
            data=pairs.to_dict("records"),
            style_table={"overflowX": "auto"},
            style_header={"backgroundColor": COLORS["dark"], "color": COLORS["light"],
                          "fontWeight": "bold"},
            style_cell={"backgroundColor": COLORS["card_bg"], "color": COLORS["light"],
                        "border": "1px solid #2c3e50", "padding": "8px"},
            page_size=10,
        )

        return (
            dcc.Graph(figure=fig_pkts, config={"displayModeBar": False}),
            dcc.Graph(figure=fig_bytes, config={"displayModeBar": False}),
            table,
        )
