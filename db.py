"""
AstraeaDB database connection manager.

Wraps the AstraeaDB JSON/TCP client with reconnection logic, timeout
handling, and convenience methods for the queries used by the dashboard.

The JSON/TCP protocol is newline-delimited JSON on the configured port
(default 7687).  Each request is ``{"type": "...", ...}\\n`` and each
response is ``{"status": "ok"|"error", "data": {...}}\\n``.

A minimal JSON/TCP client is bundled inline so the dashboard has **zero
external AstraeaDB dependencies** — the official ``astraeadb`` package is
not required.
"""

from __future__ import annotations

import json
import logging
import socket
from typing import Any, Optional

import config

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Minimal bundled JSON/TCP client (mirrors official astraeadb.JsonClient)
# ---------------------------------------------------------------------------

class JsonClient:
    """Lightweight AstraeaDB client using newline-delimited JSON over TCP.

    This is a self-contained implementation with no external dependencies.
    It provides the subset of the official client API needed by the dashboard:
    ``ping``, ``query`` (GQL), and ``get_edge``.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 7687,
        timeout: float = 120.0,
        auth_token: str | None = None,
    ):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.auth_token = auth_token
        self._sock: Optional[socket.socket] = None

    # -- lifecycle ----------------------------------------------------------

    def connect(self) -> None:
        """Open the TCP connection to AstraeaDB."""
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.settimeout(self.timeout)
        self._sock.connect((self.host, self.port))
        logger.info("Connected to AstraeaDB at %s:%s", self.host, self.port)

    def close(self) -> None:
        """Close the TCP connection."""
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
            logger.info("Disconnected from AstraeaDB")

    @property
    def connected(self) -> bool:
        return self._sock is not None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *args):
        self.close()

    # -- wire protocol ------------------------------------------------------

    def _send(self, request: dict) -> dict:
        """Send a JSON request and read the JSON response line."""
        if not self._sock:
            raise ConnectionError("Not connected — call connect() first")
        if self.auth_token:
            request["auth_token"] = self.auth_token
        data = json.dumps(request) + "\n"
        self._sock.sendall(data.encode("utf-8"))
        buf = b""
        while b"\n" not in buf:
            chunk = self._sock.recv(65536)
            if not chunk:
                raise ConnectionError("Server closed connection")
            buf += chunk
        line = buf.split(b"\n", 1)[0]
        return json.loads(line)

    def _send_ok(self, request: dict) -> dict:
        """Send a request and return the ``data`` payload, raising on error."""
        resp = self._send(request)
        if resp.get("status") == "error":
            raise RuntimeError(f"AstraeaDB error: {resp.get('message', 'unknown')}")
        return resp.get("data", {})

    # -- API methods used by the dashboard ----------------------------------

    def ping(self) -> dict:
        """Health-check. Returns server version information."""
        return self._send_ok({"type": "Ping"})

    def query(self, gql: str) -> dict:
        """Execute a GQL query.  Returns ``{columns, rows, stats}``."""
        return self._send_ok({"type": "Query", "gql": gql})

    def get_edge(self, edge_id: int) -> dict:
        """Fetch a single edge by ID (includes ``valid_from`` / ``valid_to``)."""
        return self._send_ok({"type": "GetEdge", "id": edge_id})


# ---------------------------------------------------------------------------
# High-level database manager
# ---------------------------------------------------------------------------

class DatabaseManager:
    """Manages connections to AstraeaDB and provides query helpers.

    Typical usage::

        db = DatabaseManager()
        db.connect()
        nodes = db.fetch_nodes()
        edges = db.fetch_edges(skip=0, limit=5000)
        db.disconnect()
    """

    def __init__(
        self,
        host: str = config.DB_HOST,
        port: int = config.DB_PORT,
        timeout: float = config.DB_TIMEOUT,
        auth_token: str | None = config.DB_AUTH_TOKEN,
    ):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.auth_token = auth_token
        self._client: Optional[JsonClient] = None

    # -- connection lifecycle -----------------------------------------------

    def connect(self) -> bool:
        """Open a connection.  Returns ``True`` on success."""
        try:
            self._client = JsonClient(
                host=self.host,
                port=self.port,
                timeout=self.timeout,
                auth_token=self.auth_token,
            )
            self._client.connect()
            self._client.ping()
            logger.info("DatabaseManager connected and pinged successfully")
            return True
        except Exception as exc:
            logger.warning("DatabaseManager connection failed: %s", exc)
            self._client = None
            return False

    def disconnect(self) -> None:
        """Close the current connection."""
        if self._client:
            self._client.close()
            self._client = None

    def reconnect(self) -> bool:
        """Disconnect then reconnect."""
        self.disconnect()
        return self.connect()

    @property
    def connected(self) -> bool:
        return self._client is not None and self._client.connected

    # -- query helpers ------------------------------------------------------

    def fetch_nodes(self) -> list[dict]:
        """Return all IPAddress nodes as ``[{node_id, ip}, ...]``.

        GQL: ``MATCH (n:IPAddress) RETURN n``
        """
        if not self._client:
            return []
        try:
            result = self._client.query("MATCH (n:IPAddress) RETURN n")
            rows = result.get("rows", [])
            nodes = []
            for row in rows:
                # Each row is a list of column values; the first is the node.
                node = row[0] if isinstance(row, list) else row
                if isinstance(node, dict):
                    nodes.append({
                        "node_id": node.get("id"),
                        "ip": (node.get("properties") or {}).get("ip", ""),
                    })
            return nodes
        except Exception as exc:
            logger.error("fetch_nodes failed: %s", exc)
            return []

    def fetch_edges(self, skip: int = 0, limit: int = config.EDGE_BATCH_SIZE) -> list[dict]:
        """Return a batch of edges as flat dicts.

        GQL::

            MATCH (s:IPAddress)-[e]->(d:IPAddress)
            RETURN id(e), s.ip, d.ip, type(e), e.service_port,
                   e.service_name, e.flow_count, e.total_bytes
            SKIP <skip> LIMIT <limit>

        Returns list of dicts with keys:
            edge_id, src_ip, dst_ip, protocol, service_port,
            service_name, flow_count, total_bytes
        """
        if not self._client:
            return []
        try:
            gql = (
                "MATCH (s:IPAddress)-[e]->(d:IPAddress) "
                "RETURN id(e), s.ip, d.ip, type(e), e.service_port, "
                "e.service_name, e.flow_count, e.total_bytes "
                f"SKIP {skip} LIMIT {limit}"
            )
            result = self._client.query(gql)
            rows = result.get("rows", [])
            edges = []
            for row in rows:
                if isinstance(row, list) and len(row) >= 8:
                    edges.append({
                        "edge_id": row[0],
                        "src_ip": row[1],
                        "dst_ip": row[2],
                        "protocol": row[3],
                        "service_port": row[4],
                        "service_name": row[5],
                        "flow_count": row[6],
                        "total_bytes": row[7],
                    })
            return edges
        except Exception as exc:
            logger.error("fetch_edges failed: %s", exc)
            return []

    def fetch_edge_details(self, edge_id: int) -> dict | None:
        """Fetch a single edge including temporal fields.

        Returns the raw edge dict with ``valid_from`` and ``valid_to``
        (epoch milliseconds), or ``None`` on failure.
        """
        if not self._client:
            return None
        try:
            return self._client.get_edge(edge_id)
        except Exception as exc:
            logger.error("fetch_edge_details(%s) failed: %s", edge_id, exc)
            return None
