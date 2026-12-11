import json

import httpx
import pytest
from starlette.testclient import TestClient

from netdisco_mcp.client import Netdisco, NetdiscoError
from netdisco_mcp.server import create_app


def test_http_auth_and_mcp_tools():
    def upstream(request):
        if request.url.path.endswith("search/device"):
            return httpx.Response(200, json=[{"ip": "192.0.2.1", "name": "switch"}])
        return httpx.Response(200, json={"model": "test"})
    api = Netdisco("https://netdisco.example", "key", transport=httpx.MockTransport(upstream))
    with TestClient(create_app(api, "secret")) as client:
        assert client.post("/mcp").status_code == 401
        assert client.post("/mcp", headers={"Authorization": "Bearer wrong"}).status_code == 401
        headers = {"Authorization": "Bearer secret", "Accept": "application/json, text/event-stream"}
        response = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
        assert response.status_code == 200, response.text
        assert {tool["name"] for tool in response.json()["result"]["tools"]} >= {"device_info", "device_ports", "search_mac", "search_ip", "search_device", "search_node", "search_port", "search_vlan"}
        response = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "device_info", "arguments": {"device": "switch"}}})
        assert response.status_code == 200
        assert json.loads(response.json()["result"]["content"][0]["text"])["device"]["model"] == "test"


async def test_validation_and_archived_flags():
    def respond(request):
        assert request.url.params.get("archived") == "1"
        return httpx.Response(200, json={"sightings": []})
    api = Netdisco("https://example.org", "key", transport=httpx.MockTransport(respond))
    with pytest.raises(NetdiscoError):
        await api.ip("not-an-ip")
    with pytest.raises(NetdiscoError):
        await api.mac("bad")
    await api.mac("00:11:22:33:44:55", archived=True)
    await api.close()


@pytest.mark.parametrize("response", [httpx.Response(401), httpx.Response(200, text="not json"), httpx.Response(200, json="unexpected")])
async def test_upstream_errors(response):
    api = Netdisco("https://example.org", "key", transport=httpx.MockTransport(lambda request: response))
    with pytest.raises(NetdiscoError):
        await api.node("192.0.2.1")
    await api.close()


async def test_timeout():
    def timeout(request):
        raise httpx.ReadTimeout("timeout", request=request)
    api = Netdisco("https://example.org", "key", transport=httpx.MockTransport(timeout))
    with pytest.raises(NetdiscoError, match="timeout"):
        await api.node("192.0.2.1")
    await api.close()


def test_config_validation():
    with pytest.raises(ValueError):
        Netdisco("https://user:password@example.org", "key")
    with pytest.raises(ValueError):
        create_app(Netdisco("https://example.org", "key"), "")


async def test_double_encoded_device_search_and_empty_node():
    def respond(request):
        if request.url.path.endswith("search/device"):
            return httpx.Response(200, json='[{"ip":"192.0.2.1","name":"switch"}]')
        return httpx.Response(200, content=b"")
    api = Netdisco("https://example.org", "key", transport=httpx.MockTransport(respond))
    assert (await api.resolve("switch"))[0] == "192.0.2.1"
    assert await api.node("192.0.2.42") == {}
    await api.close()


def test_custom_ca_configuration(monkeypatch):
    import netdisco_mcp.server as server
    observed = {}
    monkeypatch.setenv("NETDISCO_URL", "https://example.org")
    monkeypatch.setenv("NETDISCO_API_KEY", "key")
    monkeypatch.setenv("MCP_BEARER_TOKEN", "secret")
    monkeypatch.setenv("NETDISCO_CA_FILE", "/custom/ca.pem")
    monkeypatch.setattr(server.ssl, "create_default_context", lambda cafile: observed.setdefault("ca", cafile) or True)
    monkeypatch.setattr(server, "Netdisco", lambda url, key, **kwargs: observed.update(kwargs) or object())
    monkeypatch.setattr(server, "create_app", lambda client, token: object())
    monkeypatch.setattr(server.uvicorn, "run", lambda app, **kwargs: None)
    server.main()
    assert observed["ca"] == "/custom/ca.pem"
    assert observed["verify"] == "/custom/ca.pem"


@pytest.mark.parametrize('kind,payload,expected', [
    ('device', '[{"ip":"192.0.2.1"}]', [{'ip': '192.0.2.1'}]),
    ('node', None, {}), ('port', None, []), ('vlan', [], []),
])
async def test_search_response_compatibility(kind, payload, expected):
    api = Netdisco('https://example.org', 'key', transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=payload)))
    assert (await api.search(kind, 'example'))['results'] == expected
    await api.close()


async def test_search_requires_query_or_bounded_device_listing():
    api = Netdisco('https://example.org', 'key', transport=httpx.MockTransport(
        lambda request: httpx.Response(200, json=[])))
    for kind, q in [('device', None), ('node', None), ('port', ''), ('vlan', '  ')]:
        with pytest.raises(NetdiscoError):
            await api.search(kind, q)
    assert await api.search('device', None, limit=10, offset=0) == {'results': []}
    assert await api.search('device', None, vendor='Tyrell') == {'results': []}
    with pytest.raises(NetdiscoError):
        await api.object_get('object/device/{ip}', ip='bradbury-router')
    with pytest.raises(NetdiscoError):
        await api.object_get('object/device/{ip}/port/{port}', ip='203.0.113.1', port='..')
    await api.close()
