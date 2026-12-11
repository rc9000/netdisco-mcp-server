"""Shared terminology and workflow guidance for MCP clients."""

NETDISCO_GUIDE = """Netdisco terminology and lookup workflow

Device: network infrastructure that Netdisco discovers and manages through SNMP
and other networking protocols, such as routers, switches, access points, and
managed servers.

Node: an endpoint such as a PC or printer, observed through MAC-address tables
and IP-to-MAC mappings. A node does not need to speak SNMP.

To locate a PC or printer, use search_node, search_ip, search_mac, or
all_netdisco_search. Follow a node sighting's switch and port to its infrastructure
device. A node's IP is not the canonical management IP to use for a device GET.
An empty device search does not mean an endpoint is absent; check node results.

For infrastructure details, search_device returns canonical device IPs. Choose
the intended result and pass its ip to get_device or get_device_ports. Copy the
exact port identifier from a port record's port field into get_port; do not use
the descriptive name field. If a search is ambiguous, return candidates or ask
for clarification rather than silently choosing the first result.

Distinguish active sightings from archived history, and report missing data or
upstream errors instead of inventing topology or connection details.
"""

DEVICE_GUIDANCE = (
    "In Netdisco, a device is infrastructure discovered/managed through SNMP and "
    "other networking protocols (routers, switches, access points, managed servers). "
    "For a PC or printer, search nodes instead; an empty device search does not "
    "mean the endpoint is absent."
)

NODE_GUIDANCE = (
    "In Netdisco, a node is an endpoint such as a PC or printer, observed through "
    "MAC tables and IP-to-MAC mappings; it need not speak SNMP. Follow the sighting's "
    "switch and port to the infrastructure device, not the node's IP."
)
