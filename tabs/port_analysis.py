"""
Port Analysis tab — destination port traffic breakdown.

Displays:
- Top 20 destination ports bar chart (with service name labels)
- Port-protocol heatmap (log-scale, viridis)
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from dash import Input, Output, dcc, html
import dash_bootstrap_components as dbc

import config
from utils import COLORS, port_label

if TYPE_CHECKING:
    from dash import Dash
    from data import DataStore


def layout():
    """Return the Port Analysis tab layout."""
    return html.Div([
        html.H4("Port Analysis", className="tab-title"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Top 20 Destination Ports"),
                html.Div(id="ports-top-chart"),
            ]), className="chart-card"), md=6),
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Port-Protocol Heatmap"),
                html.Div(id="ports-heatmap"),
            ]), className="chart-card"), md=6),
        ]),
    ])


def register_callbacks(app: "Dash", data_store: "DataStore") -> None:
    """Wire up Port Analysis callbacks."""

    @app.callback(
        [
            Output("ports-top-chart", "children"),
            Output("ports-heatmap", "children"),
        ],
        Input("refresh-trigger", "data"),
    )
    def update_ports(_trigger):
        edges = data_store.edges_df
        if edges.empty:
            empty = html.P("No data available", className="text-muted")
            return empty, empty

        # Filter to edges that have a valid service_port
        port_edges = edges.dropna(subset=["service_port_int"])
        if port_edges.empty:
            empty = html.P("No port data available", className="text-muted")
            return empty, empty

        # -- Top 20 destination ports bar chart -----------------------------
        top_ports = (
            port_edges.groupby(["service_port_int", "service_name"], as_index=False)["flow_count"]
            .sum()
            .nlargest(config.TOP_N, "flow_count")
            .sort_values("flow_count", ascending=True)
        )
        top_ports["label"] = top_ports.apply(
            lambda r: port_label(int(r["service_port_int"]), r["service_name"]),
            axis=1,
        )
        fig_bar = px.bar(
            top_ports, x="flow_count", y="label", orientation="h",
            labels={"flow_count": "Packet Count", "label": "Port"},
            color_discrete_sequence=[COLORS["purple"]],
        )
        fig_bar.update_layout(
            template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=10, r=10, t=10, b=10), height=450,
        )

        # -- Port-protocol heatmap ------------------------------------------
        # Cross-tabulate: protocol × service_port, sum of flow_count.
        # Keep only the top N ports for readability.
        top_port_vals = (
            port_edges.groupby("service_port_int", as_index=False)["flow_count"]
            .sum()
            .nlargest(config.HEATMAP_TOP_PORTS, "flow_count")["service_port_int"]
            .tolist()
        )
        heat_edges = port_edges[port_edges["service_port_int"].isin(top_port_vals)]
        ct = heat_edges.pivot_table(
            index="protocol", columns="service_port_int",
            values="flow_count", aggfunc="sum", fill_value=0,
        )
        # Sort columns by total traffic
        ct = ct[ct.sum().sort_values(ascending=False).index]

        # Build port labels for columns
        port_labels = []
        for p in ct.columns:
            sn = port_edges.loc[
                port_edges["service_port_int"] == p, "service_name"
            ].iloc[0] if not port_edges.loc[port_edges["service_port_int"] == p].empty else None
            port_labels.append(port_label(int(p), sn))

        # Log-scale values for better colour spread
        z = np.log10(ct.values + 1)

        fig_heat = go.Figure(data=go.Heatmap(
            z=z,
            x=port_labels,
            y=ct.index.tolist(),
            colorscale="Viridis",
            colorbar=dict(title="log10(packets+1)"),
            hovertemplate="Port: %{x}<br>Protocol: %{y}<br>Packets: %{customdata:,}<extra></extra>",
            customdata=ct.values,
        ))
        fig_heat.update_layout(
            template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=10, r=10, t=10, b=40), height=450,
            xaxis=dict(tickangle=45),
        )

        return (
            dcc.Graph(figure=fig_bar, config={"displayModeBar": False}),
            dcc.Graph(figure=fig_heat, config={"displayModeBar": False}),
        )
