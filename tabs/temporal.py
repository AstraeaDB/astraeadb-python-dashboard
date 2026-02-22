"""
Temporal tab — traffic patterns over time.

Displays:
- Packet rate over time (line chart with smoothing)
- Traffic volume by protocol (stacked area chart)
- Flow duration distribution (histogram, log-scale x-axis)
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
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
    """Return the Temporal tab layout."""
    return html.Div([
        html.H4("Temporal Analysis", className="tab-title"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Packet Rate Over Time"),
                html.Div(id="temporal-rate-chart"),
            ]), className="chart-card"), md=12),
        ], className="mb-4"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Traffic Volume by Protocol Over Time"),
                html.Div(id="temporal-volume-chart"),
            ]), className="chart-card"), md=6),
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Flow Duration Distribution"),
                html.Div(id="temporal-duration-chart"),
            ]), className="chart-card"), md=6),
        ]),
    ])


def register_callbacks(app: "Dash", data_store: "DataStore") -> None:
    """Wire up Temporal tab callbacks."""

    @app.callback(
        [
            Output("temporal-rate-chart", "children"),
            Output("temporal-volume-chart", "children"),
            Output("temporal-duration-chart", "children"),
        ],
        Input("refresh-trigger", "data"),
    )
    def update_temporal(_trigger):
        edges = data_store.edges_df
        has_ts = (
            not edges.empty
            and "timestamp" in edges.columns
            and edges["timestamp"].notna().any()
        )

        # -- Packet rate over time ------------------------------------------
        if has_ts:
            ts_edges = edges.dropna(subset=["timestamp"])
            # Floor to second
            ts_edges = ts_edges.copy()
            ts_edges["second"] = ts_edges["timestamp"].dt.floor("s")
            rate = (
                ts_edges.groupby("second", as_index=False)["flow_count"]
                .sum()
                .sort_values("second")
            )

            fig_rate = go.Figure()
            fig_rate.add_trace(go.Scatter(
                x=rate["second"], y=rate["flow_count"],
                mode="lines", name="Packets/sec",
                line=dict(color=COLORS["primary"], width=1),
            ))

            # Smoothing (rolling average approximating LOESS)
            if len(rate) > 10:
                window = max(3, int(len(rate) * config.LOESS_SPAN))
                smoothed = rate["flow_count"].rolling(window, center=True, min_periods=1).mean()
                fig_rate.add_trace(go.Scatter(
                    x=rate["second"], y=smoothed,
                    mode="lines", name="Smoothed",
                    line=dict(color=COLORS["danger"], width=2),
                ))

            fig_rate.update_layout(
                template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=10, r=10, t=10, b=10), height=300,
                xaxis_title="Time", yaxis_title="Packets",
                legend=dict(orientation="h", yanchor="bottom", y=1.02),
            )
            rate_chart = dcc.Graph(figure=fig_rate, config={"displayModeBar": False})
        else:
            rate_chart = html.P(
                "Timestamp data not yet loaded — data loads in the background.",
                className="text-muted",
            )

        # -- Traffic volume by protocol stacked area ------------------------
        if has_ts:
            ts_edges2 = edges.dropna(subset=["timestamp"]).copy()
            ts_edges2["second"] = ts_edges2["timestamp"].dt.floor("s")
            vol = (
                ts_edges2.groupby(["second", "protocol"], as_index=False)["flow_count"]
                .sum()
                .sort_values("second")
            )
            fig_vol = px.area(
                vol, x="second", y="flow_count", color="protocol",
                labels={"flow_count": "Packets", "second": "Time"},
            )
            fig_vol.update_layout(
                template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=10, r=10, t=10, b=10), height=350,
                legend=dict(orientation="h", yanchor="bottom", y=1.02),
            )
            vol_chart = dcc.Graph(figure=fig_vol, config={"displayModeBar": False})
        else:
            vol_chart = html.P(
                "Timestamp data not yet loaded.", className="text-muted",
            )

        # -- Flow duration distribution -------------------------------------
        if has_ts and edges["flow_duration_s"].notna().any():
            durations = edges.loc[
                edges["flow_duration_s"].notna() & (edges["flow_duration_s"] > 0),
                "flow_duration_s",
            ]
            if not durations.empty:
                fig_dur = px.histogram(
                    durations, nbins=config.HISTOGRAM_BINS,
                    labels={"value": "Duration (s)", "count": "Flows"},
                    color_discrete_sequence=[COLORS["info"]],
                    log_x=True,
                )
                fig_dur.update_layout(
                    template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    margin=dict(l=10, r=10, t=10, b=10), height=350,
                    xaxis_title="Duration (s) — log scale",
                    yaxis_title="Number of Flows",
                    showlegend=False,
                )
                dur_chart = dcc.Graph(figure=fig_dur, config={"displayModeBar": False})
            else:
                dur_chart = html.P("No flow durations > 0", className="text-muted")
        else:
            dur_chart = html.P(
                "Timestamp data not yet loaded.", className="text-muted",
            )

        return rate_chart, vol_chart, dur_chart
