"""
AstraeaDB Python Dashboard — main application entry point.

This Dash application connects to AstraeaDB (a Rust-based temporal graph
database) and presents an interactive SIEM-style dashboard for analysing
network traffic captured by pcap-to-graph.

Seven analytical tabs mirror the R Shiny dashboard:
    1. Overview        — high-level metrics and protocol distribution
    2. Top Talkers     — busiest sources and conversations
    3. Port Analysis   — destination port breakdown and heatmap
    4. Temporal        — traffic patterns over time
    5. Network Graph   — interactive graph, community detection, PageRank
    6. Anomalies       — scanner detection, port recon, asymmetry
    7. Payload         — flow size, packet size, and packets-per-flow

Usage::

    python app.py

Then open http://localhost:8050 in your browser.
"""

from __future__ import annotations

import logging
import threading
import time

import dash
from dash import Input, Output, State, callback_context, dcc, html
import dash_bootstrap_components as dbc

import config
from data import DataStore
from db import DatabaseManager
from tabs import all_layouts, register_all_callbacks

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Shared state
# ---------------------------------------------------------------------------
db = DatabaseManager()
data_store = DataStore()

# ---------------------------------------------------------------------------
# Dash application
# ---------------------------------------------------------------------------
app = dash.Dash(
    __name__,
    external_stylesheets=[dbc.themes.DARKLY],
    suppress_callback_exceptions=True,
    title="AstraeaDB Dashboard",
    update_title="Loading...",
)

# ---------------------------------------------------------------------------
# Tab definitions (order matters for sidebar navigation)
# ---------------------------------------------------------------------------
TAB_DEFS = [
    ("overview",      "Overview"),
    ("top_talkers",   "Top Talkers"),
    ("port_analysis", "Port Analysis"),
    ("temporal",      "Temporal"),
    ("network_graph", "Network Graph"),
    ("anomalies",     "Anomalies"),
    ("payload",       "Payload"),
]

# Pre-build all tab layouts so they stay in the DOM (hidden/shown).
_tab_layouts = all_layouts()

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
sidebar = html.Div(
    className="sidebar",
    children=[
        html.H3("AstraeaDB SIEM"),
        html.Hr(style={"borderColor": "#2c3e50"}),

        # Connection status
        html.Div(id="sidebar-status", className="text-center"),

        # Edge loading progress
        html.Div(id="sidebar-progress", className="text-center progress-text"),

        # Manual refresh button
        dbc.Button(
            "Refresh Data", id="btn-refresh", color="primary",
            className="btn-refresh mb-3", size="sm",
        ),

        html.Hr(style={"borderColor": "#2c3e50"}),

        # Navigation links
        dbc.Nav(
            [
                dbc.NavLink(
                    label, id=f"nav-{tid}", href="#",
                    active=(tid == "overview"),
                    className="nav-link",
                )
                for tid, label in TAB_DEFS
            ],
            vertical=True,
            pills=True,
        ),
    ],
)

# ---------------------------------------------------------------------------
# Main content area
# ---------------------------------------------------------------------------
content = html.Div(
    className="main-content",
    children=[
        # Hidden store that triggers tab updates after a data refresh.
        dcc.Store(id="refresh-trigger", data=0),

        # Timer-based refresh components.
        dcc.Interval(id="auto-refresh", interval=config.AUTO_REFRESH_INTERVAL_MS,
                     n_intervals=0),
        dcc.Interval(id="edge-loader-tick", interval=config.EDGE_LOADER_INTERVAL_MS,
                     n_intervals=0),
        dcc.Interval(id="ts-loader-tick", interval=config.TIMESTAMP_FETCHER_INTERVAL_MS,
                     n_intervals=0),

        # Loading spinner wraps the tab content area.
        dcc.Loading(
            id="loading-content",
            type="circle",
            color=config.DASH_DEBUG and "#3498db" or "#3498db",
            children=html.Div(id="tab-content"),
        ),
    ],
)

app.layout = html.Div([sidebar, content])

# ---------------------------------------------------------------------------
# Register all tab callbacks
# ---------------------------------------------------------------------------
register_all_callbacks(app, data_store)

# ---------------------------------------------------------------------------
# Navigation callback — switch visible tab
# ---------------------------------------------------------------------------
@app.callback(
    [Output("tab-content", "children")]
    + [Output(f"nav-{tid}", "active") for tid, _ in TAB_DEFS],
    [Input(f"nav-{tid}", "n_clicks") for tid, _ in TAB_DEFS],
    prevent_initial_call=False,
)
def switch_tab(*args):
    """Show the selected tab and highlight the active nav link."""
    ctx = callback_context
    # Determine which tab was clicked (default: overview).
    active_tab = "overview"
    if ctx.triggered and ctx.triggered[0]["prop_id"] != ".":
        prop = ctx.triggered[0]["prop_id"]  # e.g. "nav-overview.n_clicks"
        active_tab = prop.split(".")[0].replace("nav-", "")

    layout_component = _tab_layouts.get(active_tab, _tab_layouts["overview"])
    active_flags = [tid == active_tab for tid, _ in TAB_DEFS]
    return [layout_component] + active_flags


# ---------------------------------------------------------------------------
# Data refresh callbacks
# ---------------------------------------------------------------------------

@app.callback(
    Output("refresh-trigger", "data"),
    [
        Input("auto-refresh", "n_intervals"),
        Input("btn-refresh", "n_clicks"),
    ],
    State("refresh-trigger", "data"),
    prevent_initial_call=False,
)
def refresh_data(n_intervals, n_clicks, current):
    """Trigger a full data reload on timer tick or manual button press."""
    ctx = callback_context
    is_manual = (
        ctx.triggered
        and ctx.triggered[0]["prop_id"] == "btn-refresh.n_clicks"
    )
    if is_manual:
        data_store.reset()

    # Attempt connection if not connected.
    if not db.connected:
        db.connect()

    if db.connected:
        if data_store.edges_df.empty or is_manual:
            data_store.load_all_data(db)
        elif len(data_store.nodes_df) == 0:
            data_store.load_all_data(db)

    return (current or 0) + 1


@app.callback(
    Output("edge-loader-tick", "disabled"),
    Input("edge-loader-tick", "n_intervals"),
    prevent_initial_call=True,
)
def background_edge_loader(_n):
    """Incrementally load more edges in the background."""
    if db.connected and not data_store.edges_fully_loaded:
        data_store.load_edge_batch(db)
    return data_store.edges_fully_loaded


@app.callback(
    Output("ts-loader-tick", "disabled"),
    Input("ts-loader-tick", "n_intervals"),
    prevent_initial_call=True,
)
def background_timestamp_loader(_n):
    """Fetch timestamps for edges that don't have them yet."""
    if db.connected:
        data_store.load_timestamps(db)
    # Never disable — timestamps may be needed for newly loaded edges.
    return False


# ---------------------------------------------------------------------------
# Sidebar status + progress
# ---------------------------------------------------------------------------

@app.callback(
    [
        Output("sidebar-status", "children"),
        Output("sidebar-progress", "children"),
    ],
    Input("refresh-trigger", "data"),
)
def update_sidebar_status(_trigger):
    """Update the connection badge and edge-loading progress text."""
    if db.connected:
        badge = html.Span("Connected", className="status-badge status-connected")
    else:
        badge = html.Span("Disconnected", className="status-badge status-disconnected")

    edge_count = len(data_store.edges_df)
    node_count = len(data_store.nodes_df)
    loaded = "fully loaded" if data_store.edges_fully_loaded else "loading..."
    progress = f"{node_count} nodes | {edge_count} edges ({loaded})"

    return badge, progress


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    logger.info(
        "Starting AstraeaDB Dashboard on http://%s:%s",
        config.DASH_HOST, config.DASH_PORT,
    )
    app.run(
        host=config.DASH_HOST,
        port=config.DASH_PORT,
        debug=config.DASH_DEBUG,
    )
