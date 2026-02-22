"""
Data fetching, processing, and caching layer.

The :class:`DataStore` holds the current dashboard state as pandas DataFrames,
and provides methods to refresh from AstraeaDB, enrich computed columns, and
progressively load edges and timestamps in the background.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

import pandas as pd

import config
from db import DatabaseManager

logger = logging.getLogger(__name__)


class DataStore:
    """In-memory cache of the dashboard data.

    Attributes:
        nodes_df:  DataFrame with columns ``[node_id, ip]``.
        edges_df:  DataFrame with columns
            ``[edge_id, src_ip, dst_ip, protocol, service_port,
              service_name, flow_count, total_bytes,
              valid_from, valid_to, timestamp, timestamp_end,
              flow_duration_s, service_port_int]``.
        edges_fully_loaded:  ``True`` when paginated loading is complete.
        last_refresh:  Epoch time of the most recent refresh.
    """

    def __init__(self) -> None:
        self.nodes_df: pd.DataFrame = pd.DataFrame(columns=["node_id", "ip"])
        self.edges_df: pd.DataFrame = self._empty_edges()
        self.edges_fully_loaded: bool = False
        self.last_refresh: float = 0.0
        # Track which edge IDs already have timestamps fetched.
        self._ts_fetched: set[int] = set()

    # -- empty scaffold -----------------------------------------------------

    @staticmethod
    def _empty_edges() -> pd.DataFrame:
        """Return an empty edges DataFrame with the full column set."""
        return pd.DataFrame(columns=[
            "edge_id", "src_ip", "dst_ip", "protocol",
            "service_port", "service_name", "flow_count", "total_bytes",
            "valid_from", "valid_to", "timestamp", "timestamp_end",
            "flow_duration_s", "service_port_int",
        ])

    # -- full refresh -------------------------------------------------------

    def load_all_data(self, db: DatabaseManager) -> None:
        """Full refresh: fetch nodes and the first batch of edges.

        Subsequent edge batches are loaded incrementally via
        :meth:`load_edge_batch`.
        """
        logger.info("Starting full data refresh")
        self.edges_fully_loaded = False
        self._ts_fetched.clear()

        # Nodes
        raw_nodes = db.fetch_nodes()
        if raw_nodes:
            self.nodes_df = pd.DataFrame(raw_nodes)
        else:
            self.nodes_df = pd.DataFrame(columns=["node_id", "ip"])

        # First edge batch
        raw_edges = db.fetch_edges(skip=0, limit=config.EDGE_BATCH_SIZE)
        if raw_edges:
            self.edges_df = pd.DataFrame(raw_edges)
            self._enrich_edges()
            if len(raw_edges) < config.EDGE_BATCH_SIZE:
                self.edges_fully_loaded = True
        else:
            self.edges_df = self._empty_edges()
            self.edges_fully_loaded = True

        self.last_refresh = time.time()
        logger.info(
            "Loaded %d nodes, %d edges (fully_loaded=%s)",
            len(self.nodes_df), len(self.edges_df), self.edges_fully_loaded,
        )

    # -- incremental loading ------------------------------------------------

    def load_edge_batch(self, db: DatabaseManager) -> int:
        """Fetch the next batch of edges.  Returns count of new edges.

        Call this repeatedly (e.g. every 3 s) until
        :attr:`edges_fully_loaded` is ``True``.
        """
        if self.edges_fully_loaded:
            return 0
        skip = len(self.edges_df)
        raw = db.fetch_edges(skip=skip, limit=config.EDGE_BATCH_SIZE)
        if not raw:
            self.edges_fully_loaded = True
            return 0
        new_df = pd.DataFrame(raw)
        self.edges_df = pd.concat([self.edges_df, new_df], ignore_index=True)
        self._enrich_edges()
        if len(raw) < config.EDGE_BATCH_SIZE:
            self.edges_fully_loaded = True
        logger.info(
            "Loaded %d more edges (total %d, fully_loaded=%s)",
            len(raw), len(self.edges_df), self.edges_fully_loaded,
        )
        return len(raw)

    def load_timestamps(self, db: DatabaseManager) -> int:
        """Fetch timestamps for a batch of edges missing them.

        Returns the number of edges updated.
        """
        if self.edges_df.empty:
            return 0
        # Find edges without timestamps
        needs_ts = self.edges_df.loc[
            self.edges_df["valid_from"].isna()
            & ~self.edges_df["edge_id"].isin(self._ts_fetched)
        ]
        if needs_ts.empty:
            return 0
        batch_ids = needs_ts["edge_id"].head(config.TIMESTAMP_BATCH_SIZE).tolist()
        updated = 0
        for eid in batch_ids:
            self._ts_fetched.add(eid)
            detail = db.fetch_edge_details(eid)
            if detail and detail.get("valid_from") is not None:
                mask = self.edges_df["edge_id"] == eid
                vf = detail["valid_from"]
                vt = detail.get("valid_to")
                self.edges_df.loc[mask, "valid_from"] = vf
                self.edges_df.loc[mask, "valid_to"] = vt
                updated += 1
        if updated:
            self._compute_temporal_columns()
        return updated

    # -- enrichment ---------------------------------------------------------

    def _enrich_edges(self) -> None:
        """Add computed columns to edges_df."""
        df = self.edges_df

        # service_port as integer (nullable)
        df["service_port_int"] = pd.to_numeric(df["service_port"], errors="coerce")

        # Fill service_name from our local mapping where missing
        from utils import port_to_service
        mask = df["service_name"].isna() | (df["service_name"] == "")
        df.loc[mask, "service_name"] = df.loc[mask, "service_port_int"].apply(
            lambda p: port_to_service(p) if pd.notna(p) else "Unknown"
        )

        # Ensure numeric types
        for col in ("flow_count", "total_bytes"):
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0).astype(int)

        # Initialize temporal columns if missing
        for col in ("valid_from", "valid_to"):
            if col not in df.columns:
                df[col] = pd.NA

        self._compute_temporal_columns()

    def _compute_temporal_columns(self) -> None:
        """Derive timestamp and duration columns from valid_from / valid_to."""
        df = self.edges_df
        # Convert epoch-ms to numeric, dropping non-finite / overflow values.
        vf = pd.to_numeric(df["valid_from"], errors="coerce")
        vt = pd.to_numeric(df["valid_to"], errors="coerce")

        # Clamp to a safe range for pd.to_datetime (year 1677–2262 in ns).
        max_ms = 9.2e15  # ~year 2261
        vf = vf.where(vf.between(0, max_ms))
        vt = vt.where(vt.between(0, max_ms))

        df["timestamp"] = pd.to_datetime(vf, unit="ms", errors="coerce", utc=True)
        df["timestamp_end"] = pd.to_datetime(vt, unit="ms", errors="coerce", utc=True)
        df["flow_duration_s"] = (vt - vf) / 1000.0

    # -- reset --------------------------------------------------------------

    def reset(self) -> None:
        """Clear all cached data (used before a full refresh)."""
        self.nodes_df = pd.DataFrame(columns=["node_id", "ip"])
        self.edges_df = self._empty_edges()
        self.edges_fully_loaded = False
        self.last_refresh = 0.0
        self._ts_fetched.clear()
