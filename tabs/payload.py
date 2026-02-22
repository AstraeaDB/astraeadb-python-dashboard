"""
Payload tab — flow size and packet-level statistics.

Displays:
- Flow size distribution histogram (log-scale x-axis)
- Average packet size by protocol (violin/box chart)
- Packets per flow distribution histogram (log-scale x-axis)
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import plotly.express as px
import plotly.graph_objects as go
from dash import Input, Output, dcc, html
import dash_bootstrap_components as dbc

import config
from utils import COLORS

if TYPE_CHECKING:
    from dash import Dash
    from data import DataStore


def layout():
    """Return the Payload tab layout."""
    return html.Div([
        html.H4("Payload Analysis", className="tab-title"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Flow Size Distribution"),
                html.Div(id="payload-size-chart"),
            ]), className="chart-card"), md=6),
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Avg Packet Size by Protocol"),
                html.Div(id="payload-avg-chart"),
            ]), className="chart-card"), md=6),
        ], className="mb-4"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Packets per Flow Distribution"),
                html.Div(id="payload-pktflow-chart"),
            ]), className="chart-card"), md=12),
        ]),
    ])


def register_callbacks(app: "Dash", data_store: "DataStore") -> None:
    """Wire up Payload tab callbacks."""

    @app.callback(
        [
            Output("payload-size-chart", "children"),
            Output("payload-avg-chart", "children"),
            Output("payload-pktflow-chart", "children"),
        ],
        Input("refresh-trigger", "data"),
    )
    def update_payload(_trigger):
        edges = data_store.edges_df
        if edges.empty:
            empty = html.P("No data available", className="text-muted")
            return empty, empty, empty

        # -- Flow size distribution (total_bytes, log-x) --------------------
        sizes = edges.loc[edges["total_bytes"] > 0, "total_bytes"]
        if not sizes.empty:
            fig_size = px.histogram(
                sizes, nbins=config.HISTOGRAM_BINS,
                labels={"value": "Flow Size (bytes)", "count": "Flows"},
                color_discrete_sequence=[COLORS["primary"]],
                log_x=True,
            )
            fig_size.update_layout(
                template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=10, r=10, t=10, b=10), height=350,
                xaxis_title="Flow Size (bytes) — log scale",
                yaxis_title="Number of Flows",
                showlegend=False,
            )
            size_chart = dcc.Graph(figure=fig_size, config={"displayModeBar": False})
        else:
            size_chart = html.P("No flow size data", className="text-muted")

        # -- Avg packet size by protocol (violin + box) ---------------------
        pkt_df = edges.loc[edges["flow_count"] > 0].copy()
        pkt_df["avg_pkt_size"] = pkt_df["total_bytes"] / pkt_df["flow_count"]
        protocols = pkt_df["protocol"].nunique()

        if protocols >= 2 and len(pkt_df) > 5:
            fig_avg = go.Figure()
            for proto in pkt_df["protocol"].unique():
                subset = pkt_df.loc[pkt_df["protocol"] == proto, "avg_pkt_size"]
                fig_avg.add_trace(go.Violin(
                    y=subset, name=proto, box_visible=True,
                    meanline_visible=True, line_color=COLORS["info"],
                ))
            fig_avg.update_layout(
                template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=10, r=10, t=10, b=10), height=350,
                yaxis_title="Avg Packet Size (bytes)",
                showlegend=False,
            )
            avg_chart = dcc.Graph(figure=fig_avg, config={"displayModeBar": False})
        elif not pkt_df.empty:
            # Fallback: histogram if only one protocol
            fig_avg = px.histogram(
                pkt_df, x="avg_pkt_size", nbins=config.HISTOGRAM_BINS,
                labels={"avg_pkt_size": "Avg Packet Size (bytes)"},
                color_discrete_sequence=[COLORS["info"]],
            )
            fig_avg.update_layout(
                template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=10, r=10, t=10, b=10), height=350,
                showlegend=False,
            )
            avg_chart = dcc.Graph(figure=fig_avg, config={"displayModeBar": False})
        else:
            avg_chart = html.P("No packet data", className="text-muted")

        # -- Packets per flow distribution (log-x) --------------------------
        flows = edges.loc[edges["flow_count"] > 0, "flow_count"]
        if not flows.empty:
            fig_pkt = px.histogram(
                flows, nbins=config.HISTOGRAM_BINS,
                labels={"value": "Packets per Flow", "count": "Flows"},
                color_discrete_sequence=[COLORS["success"]],
                log_x=True,
            )
            fig_pkt.update_layout(
                template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=10, r=10, t=10, b=10), height=350,
                xaxis_title="Packets per Flow — log scale",
                yaxis_title="Number of Flows",
                showlegend=False,
            )
            pkt_chart = dcc.Graph(figure=fig_pkt, config={"displayModeBar": False})
        else:
            pkt_chart = html.P("No flow data", className="text-muted")

        return size_chart, avg_chart, pkt_chart
