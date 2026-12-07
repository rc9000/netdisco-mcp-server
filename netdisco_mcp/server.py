"""MCP tools and authenticated Streamable HTTP application."""

import hmac
import os
import ssl
from contextlib import asynccontextmanager

import uvicorn
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse

from .client import Netdisco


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
    mcp = FastMCP("Netdisco", stateless_http=True, json_response=True,
                  transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))

    @mcp.tool()
    async def device_info(device: str) -> dict:
        """Find a device by IP, name, or search term and show its details."""
        return await client.device(device)

    @mcp.tool()
    async def device_ports(device: str) -> dict:
        """Find a device by IP, name, or search term and list its ports."""
        return await client.device(device, ports=True)

    @mcp.tool()
    async def search_mac(mac: str, archived: bool = False) -> dict:
        """Find MAC address sightings, switch ports, and related node details."""
        return await client.mac(mac, archived)

    @mcp.tool()
    async def search_ip(ip: str, archived: bool = False) -> dict:
        """Find IP-to-MAC records and look up the ports for each MAC."""
        return await client.ip(ip, archived)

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
