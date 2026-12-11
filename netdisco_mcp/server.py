"""MCP tools and authenticated Streamable HTTP application."""

import hmac
import os
import ssl
from typing import Annotated

from pydantic import Field
from contextlib import asynccontextmanager

import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse

from .guidance import NETDISCO_GUIDE, DEVICE_GUIDANCE, NODE_GUIDANCE
from .client import Netdisco
from .object_tools import register_object_tools


class BearerAuth:
    def __init__(self, app, token):
        if not token or not token.isascii() or any(c.isspace() for c in token):
            raise ValueError("MCP_BEARER_TOKEN must be a nonempty ASCII token without whitespace")
        self.app = app
        self.expected = ("Bearer " + token).encode("ascii")

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            values = [value for key, value in scope["headers"] if key.lower() == b"authorization"]
            if len(values) != 1 or not hmac.compare_digest(values[0], self.expected):
                response = JSONResponse({"error": "Unauthorized"}, status_code=401,
                                        headers={"WWW-Authenticate": "Bearer"})
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def create_app(client: Netdisco, bearer_token: str):
    # A reverse proxy controls the public Host and Origin. The server is bound
    # to localhost and requires a bearer token for every request.
    mcp = FastMCP("Netdisco", instructions=NETDISCO_GUIDE, stateless_http=True, json_response=True,
                  transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

    async def device_info(device: str) -> dict:
        """Find a device by IP, name, or search term and show its details."""
        return await client.device(device)

    mcp.tool(description=device_info.__doc__ + "\n\n" + DEVICE_GUIDANCE)(device_info)

    async def device_ports(device: str) -> dict:
        """Find a device by IP, name, or search term and list its ports."""
        return await client.device(device, ports=True)

    mcp.tool(description=device_ports.__doc__ + "\n\n" + DEVICE_GUIDANCE)(device_ports)

    async def search_mac(mac: str, archived: bool = False) -> dict:
        """Find MAC address sightings, switch ports, and related node details."""
        return await client.mac(mac, archived)

    mcp.tool(description=search_mac.__doc__ + "\n\n" + NODE_GUIDANCE)(search_mac)

    async def search_ip(ip: str, archived: bool = False) -> dict:
        """Find IP-to-MAC records and look up the ports for each MAC."""
        return await client.ip(ip, archived)

    mcp.tool(description=search_ip.__doc__ + "\n\n" + NODE_GUIDANCE)(search_ip)

    async def search_device(
        q: str | None = None,
        name: str | None = None, location: str | None = None,
        dns: str | None = None, ip: str | None = None,
        description: str | None = None, mac: str | None = None,
        model: str | None = None, os: str | None = None,
        os_ver: str | None = None, vendor: str | None = None,
        layers: str | None = None, matchall: bool = False,
        fields: str | None = None, seeallcolumns: bool = False,
        limit: Annotated[int | None, Field(ge=1)] = None,
        offset: Annotated[int | None, Field(ge=0)] = None,
    ) -> dict:
        """Search devices with fuzzy q; return all matches, not one resolved device.

        q partially matches device contact, serial, chassis ID, module serials,
        location, name, description, DNS name, or any IP alias. Examples:
        q="bradbury", q="Tyrell", q="192.0.2", or a serial fragment.
        This is partial matching, not typo correction. Prefer q for broad searches.
        Optional name/location/dns/description filters are partial matches;
        ip accepts an IP address or CIDR prefix; mac matches a device/interface MAC.
        model/os/os_ver/vendor are exact filters; layers selects a supported OSI layer.
        matchall requires all filters except q to match. Omit q when using filters,
        or supply both limit and offset to page through all devices.
        fields is comma-separated Device columns or "all" (never snmp_comm);
        device_auth_tag is also supported. Default fields: ip,dns,name,location,
        model,os_ver,serial,chassis_id. seeallcolumns is deprecated; prefer fields="all".
        """
        return await client.search(
            "device", q, name=name, location=location, dns=dns, ip=ip,
            description=description, mac=mac, model=model, os=os, os_ver=os_ver,
            vendor=vendor, layers=layers, matchall=matchall, fields=fields,
            seeallcolumns=seeallcolumns, limit=limit, offset=offset,
        )

    mcp.tool(description=search_device.__doc__ + "\n\n" + DEVICE_GUIDANCE)(search_device)

    async def search_node(
        q: str, partial: bool = True, deviceports: bool = True,
        port_context: bool = False, show_vendor: bool = False,
        archived: bool = False, daterange: str | None = None,
        age_invert: bool = False,
    ) -> dict:
        """Search nodes, including clients and printers that are not devices.

        q accepts a MAC address, IPv4/IPv6 address, or hostname without its domain
        suffix. SQL wildcards (% for any sequence, _ for one character) and * are
        supported. Examples: q="origami", q="pris*", q="203.0.113.60",
        q="02:20:19:%". partial=true (this tool's default) enables partial/fuzzy
        matching without adding wildcards; partial=false requests the upstream
        non-partial behavior while explicit wildcards still work. This is not
        typo correction. Use search_ip/search_mac for exact lookups with enrichment.
        deviceports includes device-interface MACs in MAC searches; port_context
        adds uplink, neighbor, LAG and node-count context to MAC sightings.
        show_vendor includes interface vendors; archived includes historical records.
        daterange is "YYYY-MM-DD to YYYY-MM-DD"; age_invert excludes that range.
        """
        return await client.search(
            "node", q, partial=partial, deviceports=deviceports,
            port_context=port_context, show_vendor=show_vendor,
            archived=archived, daterange=daterange, age_invert=age_invert,
        )

    mcp.tool(description=search_node.__doc__ + "\n\n" + NODE_GUIDANCE)(search_node)

    @mcp.tool()
    async def search_port(
        q: str, partial: bool = True, uplink: bool = False,
        descr: bool = False, ethernet: bool = True,
    ) -> dict:
        """Search ports across devices by q: port name, VLAN number, or MAC address.

        Examples: q="origami" finds a matching port label, q="30" searches VLAN 30,
        and q="02:20:19:02:00:60" searches an interface MAC (not node sightings).
        partial=true enables partial/fuzzy text matching; partial=false disables
        partial name/description matching. Numeric VLANs and valid MAC addresses
        have their own matching rules, so this is not typo correction or universal
        substring matching. descr=true also searches port descriptions/interface
        identifiers, e.g. q="GigabitEthernet0/", descr=true. uplink includes uplinks;
        ethernet restricts results to Ethernet interfaces. Use device_ports to list
        all ports on one device, and search_node to locate an attached client MAC.
        """
        return await client.search("port", q, partial=partial, uplink=uplink,
                                   descr=descr, ethernet=ethernet)

    @mcp.tool()
    async def search_vlan(q: str) -> dict:
        """Search devices carrying a VLAN using q: a VLAN name or number.

        Examples: q="30" or q="engineering". A numeric q selects a VLAN ID;
        a text q searches by VLAN name using Netdisco's matching rules.
        The API does not document a partial/fuzzy flag for this endpoint, so do
        not assume arbitrary substrings or typo correction are supported.
        Returns matching devices, not the ports or nodes in that VLAN.
        """
        return await client.search("vlan", q)

    async def all_netdisco_search(q: str, archived: bool = False) -> dict:
        """Search devices, nodes, and VLANs concurrently using the same q.

        Use this first when you do not know which kind of network object matches.
        Device q partially matches contact, serial, chassis ID, module serials,
        location, name, description, DNS, or any IP alias. Node q accepts a MAC,
        IPv4/IPv6 address, or hostname without the domain suffix; partial matching
        is enabled and SQL %/_ or * wildcards are supported. VLAN q accepts a name
        or numeric ID, with Netdisco's own matching rules (no partial-match flag).
        Examples: q="bradbury", q="origami", q="203.0.113.60", q="30".
        Matching is endpoint-specific, not typo correction. Port search is not run.
        Node searches include device-interface MACs and port topology context;
        archived=true includes historical node records.

        Returns q, status (ok/partial/error), results grouped as device (list),
        node (object), vlan (list), and errors keyed by failed search type.
        A failed category is null; an empty list/object means no matches.
        Successful results survive failures in other categories. VLAN matches
        are devices carrying that VLAN; overlapping records are not deduplicated.
        For a GET, take device[].ip as the canonical device IP, or a node sighting's
        switch and port for get_port. Never use a client IP as the device IP.
        """
        return await client.all_search(q, archived=archived)

    mcp.tool(description=all_netdisco_search.__doc__ + "\n\n" + DEVICE_GUIDANCE + "\n\n" + NODE_GUIDANCE)(all_netdisco_search)

    @mcp.resource("netdisco://guide", name="Netdisco terminology and lookup guide",
                  description="Device versus node terminology and search-to-GET workflows.",
                  mime_type="text/plain")
    def netdisco_guide() -> str:
        return NETDISCO_GUIDE

    register_object_tools(mcp, client)

    app = mcp.streamable_http_app()
    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app):
        try:
            async with original_lifespan(app) as state:
                yield state
        finally:
            await client.close()

    app.router.lifespan_context = lifespan
    return BearerAuth(app, bearer_token)


def main():
    url = os.environ.get("NETDISCO_URL", "")
    key = os.environ.get("NETDISCO_API_KEY", "")
    token = os.environ.get("MCP_BEARER_TOKEN", "")
    ca_file = os.environ.get("NETDISCO_CA_FILE")
    verify = ssl.create_default_context(cafile=ca_file) if ca_file else True
    timeout = float(os.environ.get("NETDISCO_TIMEOUT", "15"))
    if timeout <= 0:
        raise ValueError("NETDISCO_TIMEOUT must be positive")
    client = Netdisco(url, key, timeout=timeout, verify=verify)
    app = create_app(client, token)
    uvicorn.run(app, host=os.environ.get("MCP_HOST", "127.0.0.1"),
                port=int(os.environ.get("MCP_PORT", "8000")))


if __name__ == "__main__":
    main()
