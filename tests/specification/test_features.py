import httpx
import pytest

from netdisco_mcp.client import Netdisco


@pytest.fixture
def api():
    def respond(request):
        assert request.headers["authorization"] == "Bearer netdisco-key"
        path = request.url.path
        q = request.url.params.get("q")
        if path.endswith("/search/device"):
            if q == "missing":
                return httpx.Response(200, json=[])
            if q == "switch":
                return httpx.Response(200, json=[{"ip": "192.0.2.1", "name": "switch-a"}, {"ip": "192.0.2.2", "name": "switch-b"}])
            return httpx.Response(200, json=[{"ip": "192.0.2.1", "name": "switch-a"}])
        if path.endswith("/object/device/192.0.2.1/ports"):
            return httpx.Response(200, json=[{"port": "Gi1/0/1", "up": "up"}])
        if path.endswith("/object/device/192.0.2.1"):
            return httpx.Response(200, json={"ip": "192.0.2.1", "model": "switch"})
        if path.endswith("/search/node"):
            if q == "192.0.2.42":
                return httpx.Response(200, json={"macs": [{"ip": q, "mac": "00:11:22:33:44:55", "active": True}, {"ip": q, "mac": "00:11:22:33:44:66", "active": False}]})
            if q == "00:11:22:33:44:55":
                assert request.url.params.get("port_context") == "1"
                return httpx.Response(200, json={"sightings": [{"switch": "192.0.2.1", "port": "Gi1/0/1", "time_last": "2025-01-01", "active": True}], "ips": [{"ip": "192.0.2.42"}]})
            return httpx.Response(200, json=[])
        raise AssertionError(str(request.url))
    return Netdisco("https://netdisco.example/base", "netdisco-key", transport=httpx.MockTransport(respond))


async def test_device_information(api):
    result = await api.device("switch-a")
    assert result["device"]["model"] == "switch"
    assert (await api.device("switch"))["status"] == "ambiguous"
    assert (await api.device("missing"))["status"] == "not_found"
    await api.close()


async def test_device_ports(api):
    assert (await api.device("192.0.2.1", ports=True))["ports"][0]["port"] == "Gi1/0/1"
    await api.close()


async def test_mac_search(api):
    result = await api.mac("0011.2233.4455")
    assert result["results"]["sightings"][0]["port"] == "Gi1/0/1"
    assert result["results"]["ips"][0]["ip"] == "192.0.2.42"
    await api.close()


async def test_ip_search(api):
    result = await api.ip("192.0.2.42", archived=True)
    assert len(result["records"]["macs"]) == 2
    assert result["mac_lookups"][0]["results"]["sightings"][0]["port"] == "Gi1/0/1"
    assert result["mac_lookups"][1]["results"] == {}
    await api.close()
