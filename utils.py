"""
Utility helpers for the AstraeaDB Python Dashboard.

Includes well-known port-to-service mapping, byte formatting,
and color palette constants used across tabs.
"""

from __future__ import annotations


# ---------------------------------------------------------------------------
# Well-known port → service name mapping
# ---------------------------------------------------------------------------

PORT_SERVICE_MAP: dict[int, str] = {
    7: "Echo",
    20: "FTP-Data",
    21: "FTP",
    22: "SSH",
    23: "Telnet",
    25: "SMTP",
    42: "WINS",
    43: "WHOIS",
    49: "TACACS",
    53: "DNS",
    67: "DHCP-Server",
    68: "DHCP-Client",
    69: "TFTP",
    70: "Gopher",
    79: "Finger",
    80: "HTTP",
    88: "Kerberos",
    102: "TSAP",
    110: "POP3",
    111: "RPCBind",
    119: "NNTP",
    123: "NTP",
    135: "MSRPC",
    137: "NetBIOS-NS",
    138: "NetBIOS-DGM",
    139: "NetBIOS-SSN",
    143: "IMAP",
    161: "SNMP",
    162: "SNMP-Trap",
    179: "BGP",
    194: "IRC",
    201: "AppleTalk",
    264: "BGMP",
    318: "TSP",
    381: "HP-Collect",
    383: "HP-Alarm",
    389: "LDAP",
    411: "DC-Hub",
    412: "DC-Transfer",
    443: "HTTPS",
    445: "SMB",
    464: "Kerberos-Change",
    465: "SMTPS",
    497: "Retrospect",
    500: "ISAKMP",
    502: "Modbus",
    512: "Rexec",
    513: "Rlogin",
    514: "Syslog",
    515: "LPD",
    520: "RIP",
    521: "RIPng",
    530: "RPC",
    543: "Klogin",
    544: "Kshell",
    546: "DHCPv6-Client",
    547: "DHCPv6-Server",
    548: "AFP",
    554: "RTSP",
    563: "NNTPS",
    587: "Submission",
    593: "HTTP-RPC",
    631: "IPP",
    636: "LDAPS",
    639: "MSDP",
    646: "LDP",
    691: "MSExchange",
    860: "iSCSI",
    873: "Rsync",
    902: "VMware",
    989: "FTPS-Data",
    990: "FTPS",
    993: "IMAPS",
    995: "POP3S",
    1080: "SOCKS",
    1194: "OpenVPN",
    1433: "MSSQL",
    1434: "MSSQL-Browser",
    1521: "Oracle",
    1723: "PPTP",
    1812: "RADIUS",
    1813: "RADIUS-Acct",
    1883: "MQTT",
    1900: "SSDP",
    2049: "NFS",
    2082: "cPanel",
    2083: "cPanel-SSL",
    2181: "ZooKeeper",
    2222: "SSH-Alt",
    2375: "Docker",
    2376: "Docker-SSL",
    3306: "MySQL",
    3389: "RDP",
    3690: "SVN",
    4443: "HTTPS-Alt",
    4567: "TRAM",
    5060: "SIP",
    5061: "SIPS",
    5222: "XMPP-Client",
    5269: "XMPP-Server",
    5432: "PostgreSQL",
    5672: "AMQP",
    5900: "VNC",
    5938: "TeamViewer",
    5984: "CouchDB",
    6379: "Redis",
    6443: "K8s-API",
    6514: "Syslog-TLS",
    6667: "IRC",
    6881: "BitTorrent",
    7001: "WebLogic",
    7687: "AstraeaDB",
    8000: "HTTP-Alt",
    8008: "HTTP-Alt",
    8080: "HTTP-Proxy",
    8443: "HTTPS-Alt",
    8883: "MQTT-SSL",
    8888: "HTTP-Alt",
    9090: "Prometheus",
    9092: "Kafka",
    9200: "Elasticsearch",
    9300: "ES-Transport",
    9418: "Git",
    9999: "Telnet-Alt",
    10000: "Webmin",
    11211: "Memcached",
    25565: "Minecraft",
    27017: "MongoDB",
    27018: "MongoDB-Shard",
    28015: "RethinkDB",
    50000: "SAP",
}


def port_to_service(port: int | None) -> str:
    """Map a port number to a human-readable service name.

    Returns the port number as a string if no mapping exists.
    """
    if port is None:
        return "Unknown"
    return PORT_SERVICE_MAP.get(int(port), str(port))


def port_label(port: int | None, service_name: str | None = None) -> str:
    """Create a display label like ``443 (HTTPS)`` for charts.

    Uses the provided ``service_name`` if available, otherwise falls
    back to :func:`port_to_service`.
    """
    if port is None:
        return "Unknown"
    name = service_name or port_to_service(port)
    # If the name is just the port number repeated, skip the parenthetical.
    if name == str(port):
        return str(port)
    return f"{port} ({name})"


# ---------------------------------------------------------------------------
# Byte formatting
# ---------------------------------------------------------------------------

def format_bytes(num_bytes: float | int) -> str:
    """Format a byte count as a human-readable string (e.g. ``1.23 GB``).

    Thresholds: >= 1 TB → TB, >= 1 GB → GB, >= 1 MB → MB, >= 1 KB → KB.
    """
    if num_bytes is None:
        return "0 B"
    b = float(num_bytes)
    if b >= 1e12:
        return f"{b / 1e12:.2f} TB"
    if b >= 1e9:
        return f"{b / 1e9:.2f} GB"
    if b >= 1e6:
        return f"{b / 1e6:.2f} MB"
    if b >= 1e3:
        return f"{b / 1e3:.2f} KB"
    return f"{int(b)} B"


def format_number(n: int | float) -> str:
    """Format a number with comma separators (e.g. ``1,234,567``)."""
    if n is None:
        return "0"
    return f"{int(n):,}"


# ---------------------------------------------------------------------------
# Color palette (consistent across all tabs)
# ---------------------------------------------------------------------------

COLORS = {
    "primary": "#3498db",    # Blue  — general / source IPs
    "success": "#2ecc71",    # Green — bytes / degree distribution
    "danger": "#e74c3c",     # Red   — anomalies / scanner
    "warning": "#f39c12",    # Orange — reconnaissance
    "info": "#1abc9c",       # Teal  — network graph / degree
    "purple": "#9b59b6",     # Purple — port analysis
    "dark": "#2c3e50",       # Dark blue-grey — backgrounds
    "light": "#ecf0f1",      # Light grey — text on dark bg
    "bg": "#1a1a2e",         # Dashboard background
    "card_bg": "#16213e",    # Card / panel background
    "sidebar_bg": "#0f3460", # Sidebar background
}
