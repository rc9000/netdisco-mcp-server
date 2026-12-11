"""Exercise the four documented tools against the disposable Compose stack."""
import json
import os
import time

import httpx

URL = os.environ.get("MCP_URL", "http://localhost:8000/mcp")
TOKEN = os.environ.get("MCP_BEARER_TOKEN", "demo-mcp-token")
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/json, text/event-stream"}


def call(client, name, arguments):
    response = client.post(URL, headers=HEADERS, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    })
    response.raise_for_status()
    payload = response.json()
    if "error" in payload:
        raise RuntimeError(str(payload["error"]))
    result = payload["result"]
    if result.get("isError"):
        raise RuntimeError(str(result.get("content")))
    return result.get("structuredContent") or json.loads(result["content"][0]["text"])


def main():
    with httpx.Client(timeout=10) as client:
        deadline = time.monotonic() + 180
        while True:
            try:
                device = call(client, "device_info", {"device": "tyrell-switch"})
                if device.get("status") != "ok":
                    raise RuntimeError(f"Unexpected device result: {device}")
                break
            except (httpx.HTTPError, RuntimeError, KeyError, ValueError) as error:
                if time.monotonic() >= deadline:
                    raise SystemExit(f"Demo did not become ready: {error}")
                time.sleep(2)
        assert device["device_ip"] == "192.0.2.10", device
        ports = call(client, "device_ports", {"device": "tyrell-switch"})
        assert any(row["port"] == "GigabitEthernet1/0/1" for row in ports["ports"]), ports
        mac = call(client, "search_mac", {"mac": "00:11:22:33:44:55"})
        assert any(row["port"] == "GigabitEthernet1/0/1" for row in mac["results"].get("sightings", [])), mac
        ip = call(client, "search_ip", {"ip": "192.0.2.42"})
        assert any(row["port"] == "GigabitEthernet1/0/1" for item in ip["mac_lookups"] for row in item["results"].get("sightings", [])), ip
        for address, attachment, port in [
            ("192.0.2.60", "192.0.2.10", "GigabitEthernet1/0/5"),
            ("198.51.100.60", "198.51.100.10", "GigabitEthernet1/0/4"),
            ("203.0.113.60", "203.0.113.1", "GigabitEthernet0/5"),
        ]:
            printer = call(client, "search_ip", {"ip": address})
            assert any(
                row["switch"] == attachment and row["port"] == port
                for item in printer["mac_lookups"]
                for row in item["results"].get("sightings", [])
            ), printer
            assert call(client, "device_info", {"device": address})["status"] == "not_found"
        print("All four Netdisco MCP demo tools returned the seeded data; all three node-only printers resolved.")


if __name__ == "__main__":
    main()
