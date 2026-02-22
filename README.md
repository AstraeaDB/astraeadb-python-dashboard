# AstraeaDB Python Dashboard

A Python SIEM-style dashboard for visualising network traffic stored in [AstraeaDB](https://github.com/AstraeaDB/AstraeaDB-Official). This project is the Python equivalent of the [R Shiny dashboard](https://github.com/AstraeaDB/R-AstraeaDB-example-dashboard), built with [Dash](https://dash.plotly.com/) and [Plotly](https://plotly.com/python/).

Network packet captures are ingested into AstraeaDB by [pcap-to-graph](https://github.com/AstraeaDB/pcap-to-graph), which converts raw PCAP files into a temporal graph of IP-address nodes connected by protocol-typed edges. This dashboard queries that graph and presents seven analytical views.

## Prerequisites

- **Python 3.9+**
- **AstraeaDB** running on `127.0.0.1:7687` (JSON/TCP port)
- **pcap-to-graph** (optional) to ingest PCAP data into AstraeaDB

## Installation

```bash
git clone https://github.com/AstraeaDB/astraeadb-python-dashboard.git
cd astraeadb-python-dashboard
pip install -r requirements.txt
```

## Usage

```bash
python app.py
```

Open [http://localhost:8050](http://localhost:8050) in your browser.

The dashboard will automatically connect to AstraeaDB at the configured host and port. If the database is not running, the dashboard shows empty states and retries every 60 seconds.

## Architecture

```
Browser ──── Dash Server (port 8050) ──── AstraeaDB (port 7687, JSON/TCP)
                  │                              │
                  │  app.py (layout + callbacks)  │  GQL queries:
                  │  data.py (DataStore cache)    │    MATCH (n:IPAddress) RETURN n
                  │  db.py (DatabaseManager)      │    MATCH (s)-[e]->(d) RETURN ...
                  │  tabs/*.py (7 tab modules)    │    GetEdge (temporal data)
                  │                              │
```

### Data Flow

1. **Full refresh** (on start + every 60 s): Fetch all `IPAddress` nodes and the first batch of 5,000 edges via GQL queries.
2. **Background edge loading** (every 3 s): Paginate through remaining edges in batches of 5,000 using `SKIP`/`LIMIT`.
3. **Background timestamp loading** (every 5 s): Fetch `valid_from`/`valid_to` temporal fields for 50 edges per tick via `GetEdge` API calls.
4. **Tab rendering**: Each tab callback reads from the in-memory `DataStore` (pandas DataFrames) and builds Plotly charts and Dash DataTables.

### Project Structure

```
astraeadb-python-dashboard/
├── app.py              # Main Dash app: layout, sidebar, refresh callbacks
├── config.py           # All tunable constants (host, port, intervals, thresholds)
├── db.py               # AstraeaDB connection manager + bundled JSON/TCP client
├── data.py             # DataStore: data fetching, caching, enrichment
├── utils.py            # Port-to-service mapping, byte formatting, colours
├── tabs/
│   ├── __init__.py     # Tab registry
│   ├── overview.py     # Tab 1: Metric cards, protocol distribution
│   ├── top_talkers.py  # Tab 2: Top source IPs, busiest pairs
│   ├── port_analysis.py# Tab 3: Top ports, port-protocol heatmap
│   ├── temporal.py     # Tab 4: Packet rate, traffic volume, flow durations
│   ├── network_graph.py# Tab 5: Cytoscape graph, communities, PageRank
│   ├── anomalies.py    # Tab 6: Scanners, port recon, send/recv asymmetry
│   └── payload.py      # Tab 7: Flow size, avg packet size, packets/flow
├── assets/
│   └── styles.css      # Dark theme CSS
├── requirements.txt
└── README.md
```

## Screenshots

### Overview
Four metric cards (unique IPs, total packets, protocol count, total bytes), a protocol distribution bar chart, and a protocol summary table.

![Overview tab](assets/img/overview.png)

### Temporal
Packet rate over time with a rolling-average smoother, stacked area chart of traffic volume by protocol, and a flow-duration distribution histogram (log-scale).

![Temporal tab](assets/img/temporal.png)

### Network Graph
Interactive network graph powered by [dash-cytoscape](https://dash.plotly.com/cytoscape), capped at the top 100 nodes by degree. Includes Louvain community detection (colour-coded), degree distribution histogram, community sizes table, and top 20 IPs by PageRank with centrality metrics.

![Network Graph tab](assets/img/network-graph.png)

### Payload
Flow size distribution (log-scale), average packet size by protocol (violin/box), and packets-per-flow distribution (log-scale).

![Payload tab](assets/img/payload.png)

## All Tabs

### 1. Overview
Metric cards, protocol distribution, and protocol summary table (see screenshot above).

### 2. Top Talkers
Top 20 source IPs ranked by packet count and by bytes sent, plus a table of the 20 busiest IP-pair conversations.

### 3. Port Analysis
Top 20 destination ports (labelled with service names), and a port-vs-protocol heatmap using a log-scaled viridis colour scheme.

### 4. Temporal
Packet rate, traffic volume by protocol, and flow duration distribution (see screenshot above).

### 5. Network Graph
Interactive graph with community detection and centrality metrics (see screenshot above).

### 6. Anomalies
Anomaly detection using statistical thresholds:
- **Scanners**: IPs contacting more unique destinations than the 90th percentile (min 3).
- **Port reconnaissance**: IPs probing more unique ports than the 90th percentile (min 5).
- **Send/receive asymmetry**: Scatter plot with diagonal reference line.
- **Indicators table**: Top 50 IPs by destination fan-out with full metrics.

### 7. Payload
Flow size, average packet size by protocol, and packets-per-flow distributions (see screenshot above).

## Configuration

All settings are in `config.py`:

| Setting | Default | Description |
|---------|---------|-------------|
| `DB_HOST` | `127.0.0.1` | AstraeaDB hostname |
| `DB_PORT` | `7687` | AstraeaDB JSON/TCP port |
| `DB_TIMEOUT` | `120` | Main connection timeout (seconds) |
| `AUTO_REFRESH_INTERVAL_MS` | `60000` | Auto-refresh interval |
| `EDGE_BATCH_SIZE` | `5000` | Edges per batch load |
| `TIMESTAMP_BATCH_SIZE` | `50` | Timestamps per background tick |
| `GRAPH_MAX_NODES` | `100` | Max nodes in network graph |
| `TOP_N` | `20` | Entries in top-N charts |
| `ANOMALY_PERCENTILE` | `0.9` | Anomaly detection threshold |
| `DASH_PORT` | `8050` | Dashboard server port |

## Dependencies

- [Dash](https://dash.plotly.com/) (>= 2.14) — web application framework
- [dash-bootstrap-components](https://dash-bootstrap-components.opensource.faculty.ai/) (>= 1.5) — responsive layout
- [dash-cytoscape](https://dash.plotly.com/cytoscape) (>= 0.3) — interactive graph visualization
- [Plotly](https://plotly.com/python/) (>= 5.18) — interactive charts
- [pandas](https://pandas.pydata.org/) (>= 2.1) — data manipulation
- [NetworkX](https://networkx.org/) (>= 3.2) — graph algorithms (community detection, PageRank)
- [NumPy](https://numpy.org/) (>= 1.26) — numerical operations

No AstraeaDB client package is required — `db.py` includes a self-contained JSON/TCP client.

## License

This project is provided as an example for building on AstraeaDB.
