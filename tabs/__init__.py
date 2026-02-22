"""
Tab registry for the AstraeaDB Dashboard.

Each sub-module defines a ``layout()`` function that returns the Dash
component tree for its tab, and a ``register_callbacks(app, data_store)``
function that wires up interactivity.

This package provides two convenience helpers:

- :func:`all_layouts` — returns a dict mapping tab IDs to layout functions.
- :func:`register_all_callbacks` — calls every tab's callback registrar.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from dash import Dash
    from data import DataStore

from tabs import (
    anomalies,
    network_graph,
    overview,
    payload,
    port_analysis,
    temporal,
    top_talkers,
)

# Ordered mapping of tab value → module (used for layout + callbacks).
TAB_MODULES = {
    "overview": overview,
    "top_talkers": top_talkers,
    "port_analysis": port_analysis,
    "temporal": temporal,
    "network_graph": network_graph,
    "anomalies": anomalies,
    "payload": payload,
}


def all_layouts() -> dict:
    """Return ``{tab_id: layout_component}`` for every tab."""
    return {tid: mod.layout() for tid, mod in TAB_MODULES.items()}


def register_all_callbacks(app: "Dash", data_store: "DataStore") -> None:
    """Register every tab's callbacks with the Dash app."""
    for mod in TAB_MODULES.values():
        mod.register_callbacks(app, data_store)
