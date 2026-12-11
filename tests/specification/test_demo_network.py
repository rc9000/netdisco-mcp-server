"""Live demo specification: NETDISCO_DEMO_TEST=1 pytest tests/specification/test_demo_network.py.

Run against a seeded Compose stack. Queries are read-only and scoped to demo data.
"""
import json
import os
import subprocess

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get('NETDISCO_DEMO_TEST') != '1', reason='requires the seeded Compose demo'
)


def query(sql):
    result = subprocess.run(
        ['docker', 'compose', 'exec', '-T', 'netdisco-postgresql', 'psql',
         '-U', 'netdisco', '-d', 'netdisco', '-XAt', '-v', 'ON_ERROR_STOP=1',
         '-c', f'SELECT coalesce(json_agg(t), \'[]\'::json) FROM ({sql}) t'],
        check=True, capture_output=True, text=True,
    )
    return json.loads(result.stdout)


def test_three_locations_with_three_routers_two_switches_and_three_servers():
    rows = query("""SELECT location, description, count(*) AS count FROM device
        WHERE dns LIKE '%.blade-runner.example.test' GROUP BY location, description""")
    assert {(r['location'], r['description'], r['count']) for r in rows} == {
        (location, 'Blade Runner demo ' + role, 1)
        for location, roles in [
            ('Tyrell Pyramid', ['router', 'switch', 'server']),
            ('LAPD Headquarters', ['router', 'switch', 'server']),
            ('Bradbury Building', ['router', 'server']),
        ] for role in roles
    }


def test_clients_and_printers_are_only_nodes_with_real_attachment_ports():
    rows = query("""SELECT host(nip.ip) AS ip, nip.dns,
        d.ip IS NOT NULL AS is_device, di.ip IS NOT NULL AS has_device_alias,
        n.active, p.port, p.name, p.up, n.vlan
        FROM node_ip nip LEFT JOIN device d ON d.ip = nip.ip
        LEFT JOIN device_ip di ON di.alias = nip.ip
        LEFT JOIN node n ON n.mac = nip.mac
        LEFT JOIN device_port p ON p.ip = n.switch AND p.port = n.port
        WHERE nip.dns LIKE '%-terminal.blade-runner.example.test'
           OR nip.dns LIKE '%-printer.blade-runner.example.test'""")
    assert len(rows) == 9
    assert {r['ip'] for r in rows} == {
        f'{subnet}.{host}' for subnet in ['192.0.2', '198.51.100', '203.0.113']
        for host in [42, 43, 60]
    }
    assert sum('-printer.' in r['dns'] for r in rows) == 3
    for row in rows:
        assert not row['is_device'] and not row['has_device_alias']
        assert row['active'] and row['port'] and row['up'] == 'up'
        assert row['name'] == row['dns'].split('.')[0]
        assert row['vlan'] == {'192': '10', '198': '20', '203': '30'}[row['ip'].split('.')[0]]


def test_neighbor_links_are_reciprocal_and_routers_form_a_triangle():
    rows = query("""SELECT host(p.ip) AS ip, host(p.remote_ip) AS remote_ip,
        q.remote_ip = p.ip AND q.remote_port = p.port AS reciprocal
        FROM device_port p JOIN device d ON d.ip = p.ip
        LEFT JOIN device_port q ON q.ip = p.remote_ip AND q.port = p.remote_port
        WHERE d.dns LIKE '%.blade-runner.example.test' AND p.remote_ip IS NOT NULL""")
    assert len(rows) == 16  # Five infrastructure links and three server links, both ends.
    assert all(r['reciprocal'] for r in rows)
    routers = {'192.0.2.1', '198.51.100.1', '203.0.113.1'}
    assert {(r['ip'], r['remote_ip']) for r in rows if r['ip'] in routers and r['remote_ip'] in routers} == {
        (a, b) for a in routers for b in routers if a != b
    }


def test_servers_are_devices_and_have_node_sightings():
    rows = query("""SELECT host(d.ip) AS ip, n.active, p.port
        FROM device d LEFT JOIN node_ip nip ON nip.ip = d.ip
        LEFT JOIN node n ON n.mac = nip.mac
        LEFT JOIN device_port p ON p.ip = n.switch AND p.port = n.port
        WHERE d.description = 'Blade Runner demo server'""")
    assert {r['ip'] for r in rows} == {'192.0.2.20', '198.51.100.20', '203.0.113.20'}
    assert len(rows) == 3
    assert all(r['active'] and r['port'] for r in rows)
