import asyncio
import json

import httpx
import pytest
from starlette.testclient import TestClient

from netdisco_mcp.client import Netdisco, NetdiscoError
from netdisco_mcp.server import create_app


async def test_all_search_starts_all_three_requests_before_waiting_for_results():
    started = set()
    ready = asyncio.Event()
    payloads = {'device': [{'ip': '192.0.2.1'}], 'node': {'sightings': [{'port': 'Gi0/1'}]},
                'vlan': [{'ip': '192.0.2.1'}]}

    async def respond(request):
        kind = request.url.path.rsplit('/', 1)[-1]
        assert request.url.params['q'] == 'tyrell*'
        if kind == 'node':
            assert dict(request.url.params) == {'q': 'tyrell*', 'partial': '1', 'deviceports': '1',
                                               'port_context': '1', 'archived': '1'}
        else:
            assert dict(request.url.params) == {'q': 'tyrell*'}
        started.add(kind)
        if len(started) == 3:
            ready.set()
        await asyncio.wait_for(ready.wait(), timeout=2)
        return httpx.Response(200, json=payloads[kind])

    api = Netdisco('https://example.test', 'key', transport=httpx.MockTransport(respond))
    try:
        assert await api.all_search(' tyrell* ', archived=True) == {
            'q': 'tyrell*', 'status': 'ok', 'results': payloads, 'errors': {},
        }
        assert started == {'device', 'node', 'vlan'}
    finally:
        await api.close()


@pytest.mark.parametrize('failed', [{'node'}, {'device', 'node', 'vlan'}, set()])
async def test_all_search_distinguishes_failures_from_empty_results(failed):
    def respond(request):
        kind = request.url.path.rsplit('/', 1)[-1]
        if kind in failed:
            return httpx.Response(503)
        return httpx.Response(200, json={} if kind == 'node' else [])
    api = Netdisco('https://example.test', 'key', transport=httpx.MockTransport(respond))
    try:
        result = await api.all_search('missing')
        assert result['status'] == ('error' if len(failed) == 3 else 'partial' if failed else 'ok')
        assert set(result['errors']) == failed
        assert result['results'] == {k: None if k in failed else {} if k == 'node' else []
                                     for k in ['device', 'node', 'vlan']}
    finally:
        await api.close()


def test_combined_search_is_discoverable_and_callable_over_mcp():
    def respond(request):
        if request.url.path.endswith('/node'):
            assert request.url.params['archived'] == '0'
            return httpx.Response(200, json={'macs': [{'ip': '203.0.113.60'}]})
        return httpx.Response(200, json=[])
    api = Netdisco('https://example.test', 'key', transport=httpx.MockTransport(respond))
    headers = {'Authorization': 'Bearer secret', 'Accept': 'application/json, text/event-stream'}
    with TestClient(create_app(api, 'secret')) as client:
        def rpc(method, params):
            r = client.post('/mcp', headers=headers, json={'jsonrpc': '2.0', 'id': 1,
                                                         'method': method, 'params': params})
            r.raise_for_status()
            return r.json()['result']
        tool = next(t for t in rpc('tools/list', {})['tools'] if t['name'] == 'all_netdisco_search')
        assert tool['inputSchema']['required'] == ['q']
        assert 'concurrently' in tool['description']
        result = rpc('tools/call', {'name': 'all_netdisco_search', 'arguments': {'q': 'origami'}})
        assert not result.get('isError'), result
        data = json.loads(result['content'][0]['text'])
        assert data['results']['node']['macs'][0]['ip'] == '203.0.113.60'


async def test_blank_combined_query_does_not_contact_netdisco():
    def unexpected(request):
        raise AssertionError('Blank queries must not make requests')
    api = Netdisco('https://example.test', 'key', transport=httpx.MockTransport(unexpected))
    try:
        with pytest.raises(NetdiscoError, match='empty'):
            await api.all_search('  ')
    finally:
        await api.close()
