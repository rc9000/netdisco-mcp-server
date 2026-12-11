"""Terminology is available at initialization, tool discovery, and resource read."""
import httpx
from starlette.testclient import TestClient

from netdisco_mcp.client import Netdisco
from netdisco_mcp.server import create_app


def test_netdisco_guidance_is_available_to_mcp_clients():
    def unexpected(request):
        raise AssertionError('Guidance must not require an upstream request')
    api = Netdisco('https://example.test', 'key', transport=httpx.MockTransport(unexpected))
    headers = {'Authorization': 'Bearer secret', 'Accept': 'application/json, text/event-stream'}
    with TestClient(create_app(api, 'secret')) as client:
        def rpc(method, params):
            r = client.post('/mcp', headers=headers, json={
                'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params,
            })
            r.raise_for_status()
            return r.json()['result']
        initialized = rpc('initialize', {'protocolVersion': '2025-03-26', 'capabilities': {},
                                        'clientInfo': {'name': 'specification', 'version': '1'}})
        instructions = initialized['instructions']
        for term in ['Device:', 'Node:', 'SNMP', 'PC or printer', 'switch and port', 'empty device search']:
            assert term in instructions
        assert 'overlap' not in instructions.lower()
        resources = rpc('resources/list', {})['resources']
        guide = next(r for r in resources if r['uri'] == 'netdisco://guide')
        assert guide['mimeType'] == 'text/plain'
        assert rpc('resources/read', {'uri': guide['uri']})['contents'][0]['text'] == instructions
        tools = {t['name']: t['description'] for t in rpc('tools/list', {})['tools']}
        for name in ['device_info', 'device_ports', 'search_device', 'all_netdisco_search']:
            assert 'SNMP' in tools[name] and 'empty device search' in tools[name]
        for name in ['search_node', 'search_mac', 'search_ip', 'all_netdisco_search']:
            assert 'PC or printer' in tools[name] and 'switch and port' in tools[name]
