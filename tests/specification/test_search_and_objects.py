"""Contract and end-to-end MCP coverage for the published Search and Objects GETs."""
import json
from pathlib import Path
from urllib.parse import quote

import httpx
import pytest
from starlette.testclient import TestClient

from netdisco_mcp.client import Netdisco
from netdisco_mcp.server import create_app

SPEC = json.loads((Path(__file__).parent / 'fixtures/netdisco_api.json').read_text())
HEADERS = {'Authorization': 'Bearer secret', 'Accept': 'application/json, text/event-stream'}


def tool_name(path):
    if '/search/' in path:
        return 'search_' + path.rsplit('/', 1)[-1]
    if '/port/{port}' in path:
        return 'get_port' + path.split('/port/{port}')[1].replace('/', '_')
    return 'get_' + path.split('/object/')[1].replace('/{ip}', '').replace('/{port}', '').replace('/{vlan}', '').replace('/', '_')


def rpc(client, method, params):
    response = client.post('/mcp', headers=HEADERS, json={
        'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params,
    })
    response.raise_for_status()
    return response.json()['result']


@pytest.mark.parametrize('path,operation', [(p, v['get']) for p, v in SPEC['paths'].items()])
def test_every_documented_get_has_a_typed_callable_tool(path, operation):
    args = {}
    for param in operation['parameters']:
        name = param['name']
        if param['in'] == 'path':
            args[name] = {'ip': '2001:db8::10', 'port': 'GigabitEthernet1/0/5', 'vlan': 30}[name]
        elif param['type'] == 'boolean':
            args[name] = False
        else:
            args[name] = {'q': 'origami*', 'limit': 5, 'offset': 0, 'scope': 'depth',
                          'hops': 2, 'vlan': 30, 'include': 'ips,wireless,netbios,manufacturer',
                          'daterange': '2026-01-01 to 2026-12-11'}.get(name, 'test')
    expected_path = path
    for param in operation['parameters']:
        if param['in'] == 'path':
            expected_path = expected_path.replace('{'+param['name']+'}', quote(str(args[param['name']]), safe=''))
    expected_query = {p['name']: ('0' if args[p['name']] is False else str(args[p['name']]))
                      for p in operation['parameters'] if p['in'] == 'query'}
    payload = {'sightings': []} if path.endswith('/search/node') else [{'example': 'row'}]
    seen = []

    def upstream(request):
        seen.append(request)
        assert request.method == 'GET'
        assert request.url.raw_path.split(b'?')[0].decode() == '/base' + expected_path
        assert dict(request.url.params) == expected_query
        assert request.headers['authorization'] == 'Bearer netdisco-key'
        return httpx.Response(200, json=payload)

    api = Netdisco('https://example.test/base', 'netdisco-key', transport=httpx.MockTransport(upstream))
    with TestClient(create_app(api, 'secret')) as client:
        tools = {t['name']: t for t in rpc(client, 'tools/list', {})['tools']}
        tool = tools[tool_name(path)]
        assert set(tool['inputSchema']['properties']) == {p['name'] for p in operation['parameters']}
        if '/object/' in path and '{ip}' in path:
            assert 'search_device' in tool['description']
        if '{port}' in path:
            assert 'get_device_ports' in tool['description']
        result = rpc(client, 'tools/call', {'name': tool_name(path), 'arguments': args})
        assert not result.get('isError'), result
        assert json.loads(result['content'][0]['text'])['results'] == payload
        assert len(seen) == 1


def test_search_to_device_to_port_workflow():
    paths = []
    def upstream(request):
        paths.append(request.url.path)
        if request.url.path.endswith('/search/device'):
            assert request.url.params['q'] == 'bradbury'
            return httpx.Response(200, json=[{'ip': '203.0.113.1', 'name': 'bradbury-router'}])
        if request.url.path.endswith('/ports'):
            return httpx.Response(200, json=[{'port': 'GigabitEthernet0/5', 'name': 'origami-printer'}])
        return httpx.Response(200, json={'port': 'GigabitEthernet0/5', 'up': 'up'})
    api = Netdisco('https://example.test', 'key', transport=httpx.MockTransport(upstream))
    with TestClient(create_app(api, 'secret')) as client:
        def call(name, **args):
            return json.loads(rpc(client, 'tools/call', {'name': name, 'arguments': args})['content'][0]['text'])['results']
        device = call('search_device', q='bradbury')[0]
        port = call('get_device_ports', ip=device['ip'])[0]
        assert call('get_port', ip=device['ip'], port=port['port'])['up'] == 'up'
        assert len(paths) == 3


@pytest.mark.parametrize('name,q', [('search_node','02:20:19:%'), ('search_port','origami')])
def test_fuzzy_defaults_preserve_query(name, q):
    def upstream(request):
        assert request.url.params['q'] == q
        assert request.url.params['partial'] == '1'
        return httpx.Response(200, json={} if name == 'search_node' else [])
    api = Netdisco('https://example.test', 'key', transport=httpx.MockTransport(upstream))
    with TestClient(create_app(api, 'secret')) as client:
        result = rpc(client, 'tools/call', {'name': name, 'arguments': {'q': q}})
        assert not result.get('isError'), result
