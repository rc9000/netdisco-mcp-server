"""Live WebUI discovery check: NETDISCO_DEMO_TEST=1 pytest tests/specification/test_demo_webui.py."""
import json
import os
import subprocess
import urllib.request

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get('NETDISCO_DEMO_TEST') != '1', reason='requires the running Compose demo'
)


def test_webui_connector_configuration_and_mcp_discovery():
    config = json.loads(subprocess.run(
        ['docker', 'compose', 'config', '--format', 'json'],
        check=True, capture_output=True, text=True,
    ).stdout)
    connections = json.loads(config['services']['open-webui']['environment']['TOOL_SERVER_CONNECTIONS'])
    connection = next(c for c in connections if c['info']['id'] == 'netdisco')
    assert connection['path'] == ''  # Required by WebUI even for an MCP URL.
    assert connection['url'] == 'http://mcp:8000/mcp'

    def request(path, data=None, token=None):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = 'Bearer ' + token
        req = urllib.request.Request(
            'http://127.0.0.1:3000' + path,
            data=json.dumps(data).encode() if data is not None else None,
            headers=headers,
        )
        with urllib.request.urlopen(req, timeout=30) as response:
            return json.load(response)

    token = request('/api/v1/auths/signin', {'email': 'admin@localhost', 'password': 'admin'})['token']
    saved = request('/api/v1/configs/connectors', token=token)['TOOL_SERVER_CONNECTIONS']
    assert any(c['info']['id'] == 'netdisco' and c['config']['enable'] for c in saved)
    specs = request('/api/v1/tools/id/server:mcp:netdisco/specs', token=token)['specs']
    assert {s['name'] for s in specs} >= {'device_info', 'device_ports', 'search_mac', 'search_ip', 'search_device', 'search_node', 'search_port', 'search_vlan'}
