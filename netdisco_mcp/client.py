"""Netdisco API access and the read-only operations exposed by MCP."""

import ipaddress
import json
import re
from urllib.parse import quote, urlsplit

import httpx


class NetdiscoError(Exception):
    """An actionable upstream or input error safe to report to clients."""


def normalize_mac(value: str) -> str:
    raw = re.sub(r"[:.\-]", "", value.strip())
    if not re.fullmatch(r"[0-9a-fA-F]{12}", raw) or raw == "000000000000":
        raise NetdiscoError("Expected a valid nonzero MAC address")
    return ":".join(raw[i:i + 2] for i in range(0, 12, 2)).lower()


class Netdisco:
    def __init__(self, base_url: str, api_key: str, *, timeout: float = 15,
                 verify=True, transport=None):
        parts = urlsplit(base_url)
        if parts.scheme not in ("http", "https") or not parts.netloc or parts.username or parts.password or parts.query or parts.fragment:
            raise ValueError("NETDISCO_URL must be an HTTP(S) URL without credentials, query, or fragment")
        if not api_key.strip():
            raise ValueError("NETDISCO_API_KEY is required")
        self.base_url = base_url.rstrip("/")
        self.client = httpx.AsyncClient(
            headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
            timeout=timeout, verify=verify, transport=transport, follow_redirects=False,
        )

    async def close(self):
        await self.client.aclose()

    async def get(self, path, params=None):
        try:
            response = await self.client.get(self.base_url + "/api/v1/" + path, params=params)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise NetdiscoError(f"Netdisco returned HTTP {exc.response.status_code}") from exc
        except httpx.RequestError as exc:
            raise NetdiscoError("Could not reach Netdisco (connection, TLS, or timeout error)") from exc
        if not response.content.strip():
            return []
        try:
            return response.json()
        except ValueError as exc:
            raise NetdiscoError("Netdisco returned invalid JSON") from exc

    async def resolve(self, query):
        if not query.strip():
            raise NetdiscoError("Device query must not be empty")
        results = await self.get("search/device", {"q": query.strip()})
        # Some Netdisco versions JSON-encode the search result string twice.
        if isinstance(results, str):
            try:
                results = json.loads(results)
            except ValueError as exc:
                raise NetdiscoError("Netdisco returned invalid device search JSON") from exc
        if results is None:
            results = []
        if not isinstance(results, list) or any(not isinstance(x, dict) or not x.get("ip") for x in results):
            raise NetdiscoError("Netdisco returned an unexpected device search response")
        # Prefer an exact canonical IP, DNS name, or name over fuzzy matches.
        exact = [x for x in results if any(str(x.get(k) or "").lower() == query.strip().lower() for k in ("ip", "dns", "name"))]
        candidates = exact if exact else results
        if len(candidates) != 1:
            return None, candidates
        return candidates[0]["ip"], candidates

    async def device(self, query, ports=False):
        ip, candidates = await self.resolve(query)
        if ip is None:
            return {"status": "ambiguous" if candidates else "not_found", "candidates": candidates}
        path = "object/device/" + quote(str(ip), safe="") + ("/ports" if ports else "")
        result = await self.get(path)
        expected = list if ports else dict
        if not isinstance(result, expected):
            raise NetdiscoError("Netdisco returned an unexpected device response")
        return {"status": "ok", "device_ip": ip, "ports" if ports else "device": result}

    async def node(self, query, archived=False, context=False):
        params = {"q": query}
        # Netdisco tests parameter presence/truthiness, so false flags must be omitted.
        if archived:
            params["archived"] = "1"
        if context:
            params["port_context"] = "1"
        result = await self.get("search/node", params)
        if result is None or result == []:
            return {}
        if not isinstance(result, dict) or any(not isinstance(value, list) for value in result.values()):
            raise NetdiscoError("Netdisco returned an unexpected node search response")
        return result

    async def mac(self, mac, archived=False):
        mac = normalize_mac(mac)
        return {"mac": mac, "results": await self.node(mac, archived, context=True)}

    async def ip(self, ip, archived=False):
        try:
            ip = str(ipaddress.ip_address(ip.strip()))
        except ValueError as exc:
            raise NetdiscoError("Expected a valid IPv4 or IPv6 address") from exc
        records = await self.node(ip, archived)
        rows = records.get("macs", [])
        if any(not isinstance(row, dict) for row in rows):
            raise NetdiscoError("Netdisco returned unexpected IP records")
        macs = []
        for row in rows:
            if row.get("mac"):
                mac = normalize_mac(str(row["mac"]))
                if mac not in macs:
                    macs.append(mac)
        return {"ip": ip, "records": records, "mac_lookups": [await self.mac(mac, archived) for mac in macs]}
