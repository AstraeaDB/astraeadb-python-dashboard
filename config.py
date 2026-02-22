"""
Configuration constants for the AstraeaDB Python Dashboard.

All tunable parameters are centralized here. Modify these values
to match your AstraeaDB deployment and performance needs.
"""

# ---------------------------------------------------------------------------
# AstraeaDB connection settings
# ---------------------------------------------------------------------------
DB_HOST = "127.0.0.1"
DB_PORT = 7687

# Socket timeout in seconds for the main connection.
DB_TIMEOUT = 120

# Socket timeout for the background edge-loading connection.
EDGE_LOADER_TIMEOUT = 60

# Socket timeout for the background timestamp-fetching connection.
TIMESTAMP_FETCHER_TIMEOUT = 30

# Optional authentication token (None = no auth).
DB_AUTH_TOKEN = None

# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

# Number of edges fetched per batch during paginated loading.
EDGE_BATCH_SIZE = 5000

# Number of edge timestamps fetched per background tick.
TIMESTAMP_BATCH_SIZE = 50

# ---------------------------------------------------------------------------
# Refresh intervals (milliseconds)
# ---------------------------------------------------------------------------

# Main auto-refresh timer (re-fetch nodes, trigger background loads).
AUTO_REFRESH_INTERVAL_MS = 60_000  # 60 seconds

# Background edge-loader tick rate.
EDGE_LOADER_INTERVAL_MS = 3_000  # 3 seconds

# Background timestamp-fetcher tick rate.
TIMESTAMP_FETCHER_INTERVAL_MS = 5_000  # 5 seconds

# ---------------------------------------------------------------------------
# Visualization limits
# ---------------------------------------------------------------------------

# Maximum nodes shown in the interactive network graph (by degree).
GRAPH_MAX_NODES = 100

# Number of entries in "Top N" charts and tables.
TOP_N = 20

# Number of ports shown in the port-protocol heatmap.
HEATMAP_TOP_PORTS = 15

# Maximum rows in the anomaly indicators table.
ANOMALY_TABLE_LIMIT = 50

# Default number of histogram bins.
HISTOGRAM_BINS = 50

# Degree-distribution histogram bins.
DEGREE_BINS = 30

# Minimum node count for Louvain community detection.
LOUVAIN_MIN_NODES = 3

# LOESS / smoothing span for temporal charts.
LOESS_SPAN = 0.3

# ---------------------------------------------------------------------------
# Anomaly detection thresholds
# ---------------------------------------------------------------------------

# Percentile for scanner / recon detection.
ANOMALY_PERCENTILE = 0.9

# Minimum unique destination IPs to flag as scanner.
SCANNER_MIN_DESTINATIONS = 3

# Minimum unique destination ports to flag as reconnaissance.
RECON_MIN_PORTS = 5

# ---------------------------------------------------------------------------
# Dash server
# ---------------------------------------------------------------------------
DASH_HOST = "0.0.0.0"
DASH_PORT = 8050
DASH_DEBUG = True

# Sidebar width in pixels (matches R dashboard).
SIDEBAR_WIDTH = 220
