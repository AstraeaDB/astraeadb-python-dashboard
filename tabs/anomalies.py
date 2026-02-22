"""
Anomalies tab — detects scanning, reconnaissance, and asymmetric traffic.

Displays:
- High destination fan-out (potential scanners) bar chart
- Port reconnaissance bar chart
- Send/receive asymmetry scatter plot
- Anomaly indicators table (top 50)
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from dash import Input, Output, dcc, dash_table, html
import dash_bootstrap_components as dbc

import config
from utils import COLORS, format_bytes

if TYPE_CHECKING:
    from dash import Dash
    from data import DataStore


def layout():
    """Return the Anomalies tab layout."""
    return html.Div([
        html.H4("Anomaly Detection", className="tab-title"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("High Destination Fan-Out (Potential Scanners)"),
                html.Div(id="anomaly-scanner-chart"),
            ]), className="chart-card"), md=6),
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Port Reconnaissance"),
                html.Div(id="anomaly-recon-chart"),
            ]), className="chart-card"), md=6),
        ], className="mb-4"),
        dbc.Row([
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Send / Receive Asymmetry"),
                html.Div(id="anomaly-asymmetry-chart"),
            ]), className="chart-card"), md=6),
            dbc.Col(dbc.Card(dbc.CardBody([
                html.H5("Anomaly Indicators"),
                html.Div(id="anomaly-table"),
            ]), className="chart-card"), md=6),
        ]),
    ])


def register_callbacks(app: "Dash", data_store: "DataStore") -> None:
    """Wire up Anomalies tab callbacks."""

    @app.callback(
        [
            Output("anomaly-scanner-chart", "children"),
            Output("anomaly-recon-chart", "children"),
            Output("anomaly-asymmetry-chart", "children"),
            Output("anomaly-table", "children"),
        ],
        Input("refresh-trigger", "data"),
    )
    def update_anomalies(_trigger):
        edges = data_store.edges_df
        if edges.empty:
            empty = html.P("No data available", className="text-muted")
            return empty, empty, empty, empty

        import pandas as pd

        # Per-source aggregation
        src_agg = (
            edges.groupby("src_ip", as_index=False)
            .agg(
                unique_dst_ips=("dst_ip", "nunique"),
                unique_dst_ports=("service_port_int", "nunique"),
                packets_sent=("flow_count", "sum"),
                bytes_sent=("total_bytes", "sum"),
            )
        )

        # Per-destination aggregation (for receive stats)
        dst_agg = (
            edges.groupby("dst_ip", as_index=False)
            .agg(
                packets_received=("flow_count", "sum"),
                bytes_received=("total_bytes", "sum"),
            )
        )
        dst_agg = dst_agg.rename(columns={"dst_ip": "src_ip"})

        # Merge
        merged = src_agg.merge(dst_agg, on="src_ip", how="left").fillna(0)
        merged["send_recv_ratio"] = merged.apply(
            lambda r: r["packets_sent"] / r["packets_received"]
            if r["packets_received"] > 0 else float("inf"),
            axis=1,
        )

        # -- Scanner threshold (90th percentile, min 3) ---------------------
        scanner_thresh = max(
            merged["unique_dst_ips"].quantile(config.ANOMALY_PERCENTILE),
            config.SCANNER_MIN_DESTINATIONS,
        )
        scanners = merged[merged["unique_dst_ips"] >= scanner_thresh].sort_values(
            "unique_dst_ips", ascending=True,
        )
        if not scanners.empty:
            fig_scan = px.bar(
                scanners, x="unique_dst_ips", y="src_ip", orientation="h",
                labels={"unique_dst_ips": "Unique Destinations", "src_ip": "Source IP"},
                color_discrete_sequence=[COLORS["danger"]],
            )
            fig_scan.update_layout(
                template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=10, r=10, t=10, b=10), height=350,
            )
            scanner_chart = dcc.Graph(figure=fig_scan, config={"displayModeBar": False})
        else:
            scanner_chart = html.P("No scanners detected", className="text-muted")

        # -- Recon threshold (90th percentile, min 5) -----------------------
        recon_thresh = max(
            merged["unique_dst_ports"].quantile(config.ANOMALY_PERCENTILE),
            config.RECON_MIN_PORTS,
        )
        recon = merged[merged["unique_dst_ports"] >= recon_thresh].sort_values(
            "unique_dst_ports", ascending=True,
        )
        if not recon.empty:
            fig_recon = px.bar(
                recon, x="unique_dst_ports", y="src_ip", orientation="h",
                labels={"unique_dst_ports": "Unique Ports", "src_ip": "Source IP"},
                color_discrete_sequence=[COLORS["warning"]],
            )
            fig_recon.update_layout(
                template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=10, r=10, t=10, b=10), height=350,
            )
            recon_chart = dcc.Graph(figure=fig_recon, config={"displayModeBar": False})
        else:
            recon_chart = html.P("No port reconnaissance detected", className="text-muted")

        # -- Asymmetry scatter plot -----------------------------------------
        finite = merged[merged["send_recv_ratio"] != float("inf")].copy()
        if not finite.empty and len(finite) > 1:
            finite["log_ratio"] = np.log1p(finite["send_recv_ratio"])
            fig_asym = px.scatter(
                finite, x="packets_sent", y="packets_received",
                color="log_ratio", color_continuous_scale="Viridis",
                hover_data=["src_ip", "send_recv_ratio"],
                labels={"packets_sent": "Packets Sent",
                         "packets_received": "Packets Received",
                         "log_ratio": "log(1 + ratio)"},
            )
            # Diagonal reference line
            max_val = max(finite["packets_sent"].max(), finite["packets_received"].max())
            fig_asym.add_trace(go.Scatter(
                x=[0, max_val], y=[0, max_val],
                mode="lines", line=dict(dash="dash", color="grey"),
                showlegend=False,
            ))
            fig_asym.update_layout(
                template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(l=10, r=10, t=10, b=10), height=350,
            )
            asym_chart = dcc.Graph(figure=fig_asym, config={"displayModeBar": False})
        else:
            asym_chart = html.P("Insufficient data for asymmetry plot", className="text-muted")

        # -- Anomaly indicators table (top 50 by fan-out) -------------------
        top_anomalies = merged.nlargest(config.ANOMALY_TABLE_LIMIT, "unique_dst_ips").copy()
        top_anomalies["bytes_sent_fmt"] = top_anomalies["bytes_sent"].apply(format_bytes)
        top_anomalies["bytes_received_fmt"] = top_anomalies["bytes_received"].apply(format_bytes)
        top_anomalies["send_recv_ratio_fmt"] = top_anomalies["send_recv_ratio"].apply(
            lambda x: f"{x:.2f}" if x != float("inf") else "Inf"
        )
        table = dash_table.DataTable(
            columns=[
                {"name": "Source IP", "id": "src_ip"},
                {"name": "Dst IPs", "id": "unique_dst_ips"},
                {"name": "Dst Ports", "id": "unique_dst_ports"},
                {"name": "Pkts Sent", "id": "packets_sent", "type": "numeric",
                 "format": {"specifier": ","}},
                {"name": "Bytes Sent", "id": "bytes_sent_fmt"},
                {"name": "Pkts Recv", "id": "packets_received", "type": "numeric",
                 "format": {"specifier": ","}},
                {"name": "S/R Ratio", "id": "send_recv_ratio_fmt"},
            ],
            data=top_anomalies.to_dict("records"),
            style_table={"overflowX": "auto"},
            style_header={"backgroundColor": COLORS["dark"], "color": COLORS["light"],
                          "fontWeight": "bold"},
            style_cell={"backgroundColor": COLORS["card_bg"], "color": COLORS["light"],
                        "border": "1px solid #2c3e50", "padding": "8px",
                        "fontSize": "12px"},
            page_size=10,
        )

        return scanner_chart, recon_chart, asym_chart, table
