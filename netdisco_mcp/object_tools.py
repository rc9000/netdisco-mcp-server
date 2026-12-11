"""Read-only object routes from the Netdisco 2.122000 Objects specification.

Source: https://netdisco-demo-jyxhs.ondigitalocean.app/swagger.json
"""
from typing import Annotated, Literal

from pydantic import Field


OBJECT_ROUTES = {
    'get_device': ('object/device/{ip}', 'Returns a row from the device table'),
    'get_device_device_ips': ('object/device/{ip}/device_ips', 'Returns device_ips rows for a given device'),
    'get_device_modules': ('object/device/{ip}/modules', 'Returns modules rows for a given device'),
    'get_device_neighbors': ('object/device/{ip}/neighbors', 'Returns layer 2 neighbor relation data for a given device'),
    'get_device_nodes': ('object/device/{ip}/nodes', 'Returns the nodes found on a given Device'),
    'get_port': ('object/device/{ip}/port/{port}', 'Returns a row from the device_port table'),
    'get_port_active_nodes': ('object/device/{ip}/port/{port}/active_nodes', 'Returns active_nodes rows for a given port'),
    'get_port_active_nodes_with_age': ('object/device/{ip}/port/{port}/active_nodes_with_age', 'Returns active_nodes_with_age rows for a given port'),
    'get_port_agg_master': ('object/device/{ip}/port/{port}/agg_master', 'Returns the related agg_master table entry for a given port'),
    'get_port_last_node': ('object/device/{ip}/port/{port}/last_node', 'Returns the related last_node table entry for a given port'),
    'get_port_logs': ('object/device/{ip}/port/{port}/logs', 'Returns logs rows for a given port'),
    'get_port_neighbor': ('object/device/{ip}/port/{port}/neighbor', 'Returns the related neighbor table entry for a given port'),
    'get_port_nodes': ('object/device/{ip}/port/{port}/nodes', 'Returns nodes rows for a given port'),
    'get_port_nodes_with_age': ('object/device/{ip}/port/{port}/nodes_with_age', 'Returns nodes_with_age rows for a given port'),
    'get_port_port_vlans': ('object/device/{ip}/port/{port}/port_vlans', 'Returns port_vlans rows for a given port'),
    'get_port_power': ('object/device/{ip}/port/{port}/power', 'Returns the related power table entry for a given port'),
    'get_port_properties': ('object/device/{ip}/port/{port}/properties', 'Returns the related properties table entry for a given port'),
    'get_port_ssid': ('object/device/{ip}/port/{port}/ssid', 'Returns ssid rows for a given port'),
    'get_port_vlans': ('object/device/{ip}/port/{port}/vlans', 'Returns vlans rows for a given port'),
    'get_port_wireless': ('object/device/{ip}/port/{port}/wireless', 'Returns the related wireless table entry for a given port'),
    'get_device_port_vlans': ('object/device/{ip}/port_vlans', 'Returns port_vlans rows for a given device'),
    'get_device_ports': ('object/device/{ip}/ports', 'Returns ports rows for a given device'),
    'get_device_power_modules': ('object/device/{ip}/power_modules', 'Returns PoE module status and aggregated port statistics for a given device'),
    'get_device_powered_ports': ('object/device/{ip}/powered_ports', 'Returns powered_ports rows for a given device'),
    'get_device_ssids': ('object/device/{ip}/ssids', 'Returns ssids rows for a given device'),
    'get_device_vlans': ('object/device/{ip}/vlans', 'Returns vlans rows for a given device'),
    'get_device_vrfs': ('object/device/{ip}/vrfs', 'Returns vrfs rows for a given device'),
    'get_device_wireless_ports': ('object/device/{ip}/wireless_ports', 'Returns wireless_ports rows for a given device'),
    'get_vlan_nodes': ('object/vlan/{vlan}/nodes', 'Returns the nodes found in a given VLAN'),
}


CanonicalIP = Annotated[str, Field(description="Canonical device IP from search_device results[].ip; not a hostname or arbitrary interface alias.")]
Port = Annotated[str, Field(description="Exact port identifier from get_device_ports results[].port or search_port results[].port; not the descriptive name.")]
Vlan = Annotated[int, Field(ge=1, le=4094, description="Numeric VLAN ID from device/port VLAN records or a known VLAN search.")]
Include = Annotated[str | None, Field(description="Comma-separated related node data: wireless,ips,netbios,manufacturer. Omitted by default.")]


def register_object_tools(mcp, client):
    """Register a distinct, typed MCP tool for every documented object GET."""
    def device_tool(route):
        async def get_device_relation(ip: CanonicalIP) -> dict:
            return await client.object_get(route, ip=ip)
        return get_device_relation

    def port_tool(route):
        async def get_port_relation(ip: CanonicalIP, port: Port) -> dict:
            return await client.object_get(route, ip=ip, port=port)
        return get_port_relation

    async def get_device_nodes(
        ip: CanonicalIP, active_only: bool = True, include: Include = None,
        port_context: bool = False,
    ) -> dict:
        return await client.object_get(
            OBJECT_ROUTES["get_device_nodes"][0], ip=ip,
            active_only=active_only, include=include, port_context=port_context,
        )

    async def get_vlan_nodes(
        vlan: Vlan, active_only: bool = True, include: Include = None,
    ) -> dict:
        return await client.object_get(OBJECT_ROUTES["get_vlan_nodes"][0],
                                       vlan=vlan, active_only=active_only, include=include)

    async def get_device_neighbors(
        ip: CanonicalIP, scope: Literal["all", "cloud", "depth"] = "depth",
        hops: Annotated[int, Field(ge=0)] = 1, vlan: Vlan | None = None,
    ) -> dict:
        return await client.object_get(OBJECT_ROUTES["get_device_neighbors"][0],
                                       ip=ip, scope=scope, hops=hops, vlan=vlan)

    special = {"get_device_nodes": get_device_nodes, "get_vlan_nodes": get_vlan_nodes,
               "get_device_neighbors": get_device_neighbors}
    for name, (route, summary) in OBJECT_ROUTES.items():
        description = summary + ". GET /api/v1/" + route + ". "
        if "{ip}" in route:
            description += (
                'First call search_device(q="bradbury") and choose a matching results[].ip. '
                'Pass that canonical IP as ip; this GET does not do fuzzy matching. '
            )
        if "{port}" in route:
            description += (
                'Then call get_device_ports(ip=...) and copy results[].port into port '
                '(for example GigabitEthernet0/5), not the port label/name. '
                'Alternatively use the ip and port from search_port, or switch and port '
                'from a search_node sighting. A node IP is not the switch/device IP. '
            )
        if name == "get_vlan_nodes":
            description += (
                'Use the numeric VLAN ID, not its name. search_vlan finds devices carrying '
                'a VLAN; get_device_vlans or get_device_port_vlans exposes VLAN records. '
            )
        if name in {"get_device_nodes", "get_vlan_nodes"}:
            description += (
                'active_only=false includes inactive nodes. include accepts comma-separated '
                'wireless (SSID/signal/rates), ips, netbios, manufacturer (OUI vendor). '
            )
        if name == "get_device_nodes":
            description += 'port_context adds uplink, neighbor, LAG and node-count context. '
        if name == "get_device_neighbors":
            description += (
                'scope is depth (within hops), cloud (LLDP cloud), or all. '
                'hops applies to depth; vlan restricts devices to a numeric VLAN ID. '
            )
        description += 'The upstream JSON is returned under results; absent relations may be empty, null, or an upstream HTTP 404 error.'
        fn = special.get(name) or (port_tool(route) if "{port}" in route else device_tool(route))
        mcp.tool(name=name, description=description)(fn)
