"""
Overview tab — high-level network traffic summary.

Displays:
- Four metric cards: Unique IPs, Total Packets, Protocol Count, Total Bytes
- Protocol distribution horizontal bar chart
- Protocol summary data table
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import plotly.express as px
from dash import Input, Output, dash_table, html
import dash_bootstrap_components as dbc

from utils import COLORS, format_bytes, format_number

if TYPE_CHECKING:
    from dash import Dash
    from data import DataStore


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------

def _metric_card(card_id: str, title: str, icon: str) -> dbc.Card:
    """Create a metric card with a title, icon, and placeholder value."""
    return dbc.Card(
        dbc.CardBody([
            html.H6(title, className="card-title text-muted mb-1"),
            html.H3(id=card_id, className="card-value mb-0"),
        ]),
        className="metric-card",
    )


def layout():
    """Return the Overview tab layout."""
    return html.Div([
        html.H4("Network Traffic Overview", className="tab-title"),

        # Metric cards row
        dbc.Row([
            dbc.Col(_metric_card("overview-unique-ips", "Unique IPs", "globe"), md=3),
            dbc.Col(_metric_card("overview-total-packets", "Total Packets", "box"), md=3),
            dbc.Col(_metric_card("overview-protocol-count", "Protocols", "layers"), md=3),
            dbc.Col(_metric_card("overview-total-bytes", "Total Bytes", "database"), md=3),
        ], className="mb-4"),

        # Charts row
        dbc.Row([
            dbc.Col([
                dbc.Card(dbc.CardBody([
                    html.H5("Protocol Distribution"),
                    html.Div(id="overview-proto-chart"),
                ]), className="chart-card"),
            ], md=6),
            dbc.Col([
                dbc.Card(dbc.CardBody([
                    html.H5("Protocol Summary"),
                    html.Div(id="overview-proto-table"),
                ]), className="chart-card"),
            ], md=6),
        ]),
    ])


# ---------------------------------------------------------------------------
# Callbacks
# ---------------------------------------------------------------------------

def register_callbacks(app: "Dash", data_store: "DataStore") -> None:
    """Wire up Overview tab callbacks."""

    @app.callback(
        [
            Output("overview-unique-ips", "children"),
            Output("overview-total-packets", "children"),
            Output("overview-protocol-count", "children"),
            Output("overview-total-bytes", "children"),
            Output("overview-proto-chart", "children"),
            Output("overview-proto-table", "children"),
        ],
        Input("refresh-trigger", "data"),
    )
    def update_overview(_trigger):
        nodes = data_store.nodes_df
        edges = data_store.edges_df

        # Metric values
        unique_ips = format_number(len(nodes))
        total_packets = format_number(edges["flow_count"].sum()) if not edges.empty else "0"
        proto_count = str(edges["protocol"].nunique()) if not edges.empty else "0"
        total_bytes = format_bytes(edges["total_bytes"].sum()) if not edges.empty else "0 B"

        # Protocol distribution bar chart
        if not edges.empty:
            proto_df = (
                edges.groupby("protocol", as_index=False)["flow_count"]
                .sum()
                .sort_values("flow_count", ascending=True)
            )
            fig = px.bar(
                proto_df,
                x="flow_count",
                y="protocol",
                orientation="h",
                labels={"flow_count": "Packet Count", "protocol": "Protocol"},
                color_discrete_sequence=[COLORS["primary"]],
            )
            fig.update_layout(
                template="plotly_dark",
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=10, r=10, t=10, b=10),
                height=300,
            )
            from dash import dcc
            chart = dcc.Graph(figure=fig, config={"displayModeBar": False})
        else:
            chart = html.P("No data available", className="text-muted")

        # Protocol summary table
        if not edges.empty:
            summary = (
                edges.groupby("protocol", as_index=False)
                .agg(
                    total_bytes=("total_bytes", "sum"),
                    packet_count=("flow_count", "sum"),
                    flows=("edge_id", "count"),
                )
            )
            summary["avg_bytes"] = (summary["total_bytes"] / summary["packet_count"]).round(0)
            summary["total_bytes_fmt"] = summary["total_bytes"].apply(format_bytes)
            summary["avg_bytes_fmt"] = summary["avg_bytes"].apply(format_bytes)
            summary = summary.sort_values("packet_count", ascending=False)
            table = dash_table.DataTable(
                columns=[
                    {"name": "Protocol", "id": "protocol"},
                    {"name": "Total Bytes", "id": "total_bytes_fmt"},
                    {"name": "Avg Bytes/Pkt", "id": "avg_bytes_fmt"},
                    {"name": "Packets", "id": "packet_count", "type": "numeric",
                     "format": {"specifier": ","}},
                    {"name": "Flows", "id": "flows", "type": "numeric",
                     "format": {"specifier": ","}},
                ],
                data=summary.to_dict("records"),
                style_table={"overflowX": "auto"},
                style_header={"backgroundColor": COLORS["dark"], "color": COLORS["light"],
                              "fontWeight": "bold"},
                style_cell={"backgroundColor": COLORS["card_bg"], "color": COLORS["light"],
                            "border": "1px solid #2c3e50", "padding": "8px"},
                page_size=10,
            )
        else:
            table = html.P("No data available", className="text-muted")

        return unique_ips, total_packets, proto_count, total_bytes, chart, table
