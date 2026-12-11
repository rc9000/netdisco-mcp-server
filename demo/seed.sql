-- Public demo credentials. Re-running this seed updates only the demo rows.
BEGIN;
INSERT INTO users (username, token, token_from, token_no_expire, fullname)
VALUES ('mcp-demo', '0123456789abcdef0123456789abcdef',
        extract(epoch FROM now())::integer, true, 'MCP demo API user')
ON CONFLICT (username) DO UPDATE SET token = EXCLUDED.token,
  token_from = EXCLUDED.token_from, token_no_expire = true;

-- Fictional Los Angeles, 2019. Reuses the original demo switch and workstation
-- addresses so existing IP/MAC examples continue to work.
CREATE TEMP TABLE demo_devices (ip inet, name text, location text, role text, model text) ON COMMIT DROP;
INSERT INTO demo_devices VALUES
  ('192.0.2.1', 'tyrell-router', 'Tyrell Pyramid', 'router', 'Nexus-R3'),
  ('198.51.100.1', 'lapd-router', 'LAPD Headquarters', 'router', 'Nexus-R3'),
  ('203.0.113.1', 'bradbury-router', 'Bradbury Building', 'router', 'Nexus-R3'),
  ('192.0.2.10', 'tyrell-switch', 'Tyrell Pyramid', 'switch', 'Nexus-S24'),
  ('198.51.100.10', 'lapd-switch', 'LAPD Headquarters', 'switch', 'Nexus-S24'),
  ('192.0.2.20', 'replicant-archive', 'Tyrell Pyramid', 'server', 'Nexus-Compute'),
  ('198.51.100.20', 'esper-analysis', 'LAPD Headquarters', 'server', 'Nexus-Compute'),
  ('203.0.113.20', 'sebastian-genetics', 'Bradbury Building', 'server', 'Nexus-Compute');

INSERT INTO device (ip, name, dns, description, location, vendor, model, os,
                    os_ver, serial, layers, last_discover, last_macsuck, last_arpnip)
SELECT ip, name, name || '.blade-runner.example.test',
       'Blade Runner demo ' || role, location, 'Tyrell Network Systems', model,
       CASE WHEN role = 'server' THEN 'Linux' ELSE 'NexusOS' END,
       '2019.11', 'BR-' || upper(name),
       CASE role WHEN 'router' THEN '01100010' WHEN 'switch' THEN '01000010' ELSE '00000001' END,
       now(), now(), now()
FROM demo_devices
ON CONFLICT (ip) DO UPDATE SET name = EXCLUDED.name, dns = EXCLUDED.dns,
  description = EXCLUDED.description, location = EXCLUDED.location,
  vendor = EXCLUDED.vendor, model = EXCLUDED.model, os = EXCLUDED.os,
  os_ver = EXCLUDED.os_ver, serial = EXCLUDED.serial, layers = EXCLUDED.layers,
  last_discover = EXCLUDED.last_discover, last_macsuck = EXCLUDED.last_macsuck,
  last_arpnip = EXCLUDED.last_arpnip;

-- Delete only these management aliases; works across device_ip key versions.
DELETE FROM device_ip USING demo_devices d WHERE device_ip.ip = d.ip AND alias = d.ip;
INSERT INTO device_ip (ip, alias, dns)
SELECT ip, ip, name || '.blade-runner.example.test' FROM demo_devices;

CREATE TEMP TABLE demo_endpoints (
  ip inet, name text, mac macaddr, attachment inet, port text, vlan integer
) ON COMMIT DROP;
-- Servers also have device records. Clients and printers exist only in node/node_ip.
INSERT INTO demo_endpoints VALUES
  ('192.0.2.20', 'replicant-archive', '02:20:19:00:00:20', '192.0.2.10', 'GigabitEthernet1/0/3', 10),
  ('192.0.2.42', 'deckard-terminal', '00:11:22:33:44:55', '192.0.2.10', 'GigabitEthernet1/0/1', 10),
  ('192.0.2.43', 'rachael-terminal', '02:20:19:00:00:43', '192.0.2.10', 'GigabitEthernet1/0/4', 10),
  ('192.0.2.60', 'voight-kampff-printer', '02:20:19:00:00:60', '192.0.2.10', 'GigabitEthernet1/0/5', 10),
  ('198.51.100.20', 'esper-analysis', '02:20:19:01:00:20', '198.51.100.10', 'GigabitEthernet1/0/1', 20),
  ('198.51.100.42', 'gaff-terminal', '02:20:19:01:00:42', '198.51.100.10', 'GigabitEthernet1/0/2', 20),
  ('198.51.100.43', 'bryant-terminal', '02:20:19:01:00:43', '198.51.100.10', 'GigabitEthernet1/0/3', 20),
  ('198.51.100.60', 'retirement-report-printer', '02:20:19:01:00:60', '198.51.100.10', 'GigabitEthernet1/0/4', 20),
  ('203.0.113.20', 'sebastian-genetics', '02:20:19:02:00:20', '203.0.113.1', 'GigabitEthernet0/2', 30),
  ('203.0.113.42', 'pris-terminal', '02:20:19:02:00:42', '203.0.113.1', 'GigabitEthernet0/3', 30),
  ('203.0.113.43', 'roy-terminal', '02:20:19:02:00:43', '203.0.113.1', 'GigabitEthernet0/4', 30),
  ('203.0.113.60', 'origami-printer', '02:20:19:02:00:60', '203.0.113.1', 'GigabitEthernet0/5', 30);

CREATE TEMP TABLE demo_ports (
  ip inet, port text, name text, vlan integer, remote_ip inet, remote_port text,
  is_uplink boolean, up text
) ON COMMIT DROP;
-- Reciprocal neighbor links: router triangle and two access-switch uplinks.
INSERT INTO demo_ports VALUES
  ('192.0.2.1', 'TenGigabitEthernet0/0', 'Link to lapd-router', NULL, '198.51.100.1', 'TenGigabitEthernet0/0', true, 'up'),
  ('198.51.100.1', 'TenGigabitEthernet0/0', 'Link to tyrell-router', NULL, '192.0.2.1', 'TenGigabitEthernet0/0', true, 'up'),
  ('198.51.100.1', 'TenGigabitEthernet0/1', 'Link to bradbury-router', NULL, '203.0.113.1', 'TenGigabitEthernet0/0', true, 'up'),
  ('203.0.113.1', 'TenGigabitEthernet0/0', 'Link to lapd-router', NULL, '198.51.100.1', 'TenGigabitEthernet0/1', true, 'up'),
  ('203.0.113.1', 'TenGigabitEthernet0/1', 'Link to tyrell-router', NULL, '192.0.2.1', 'TenGigabitEthernet0/1', true, 'up'),
  ('192.0.2.1', 'TenGigabitEthernet0/1', 'Link to bradbury-router', NULL, '203.0.113.1', 'TenGigabitEthernet0/1', true, 'up'),
  ('192.0.2.1', 'GigabitEthernet0/2', 'Link to tyrell-switch', NULL, '192.0.2.10', 'GigabitEthernet1/0/24', true, 'up'),
  ('192.0.2.10', 'GigabitEthernet1/0/24', 'Link to tyrell-router', NULL, '192.0.2.1', 'GigabitEthernet0/2', true, 'up'),
  ('198.51.100.1', 'GigabitEthernet0/2', 'Link to lapd-switch', NULL, '198.51.100.10', 'GigabitEthernet1/0/24', true, 'up'),
  ('198.51.100.10', 'GigabitEthernet1/0/24', 'Link to lapd-router', NULL, '198.51.100.1', 'GigabitEthernet0/2', true, 'up'),
  ('192.0.2.10', 'GigabitEthernet1/0/2', 'Spare lab bench', 10, NULL, NULL, false, 'down');

INSERT INTO demo_ports
SELECT attachment, port, name, vlan,
       CASE WHEN ip IN (SELECT ip FROM demo_devices) THEN ip END,
       CASE WHEN ip IN (SELECT ip FROM demo_devices) THEN 'eth0' END, false, 'up'
FROM demo_endpoints;
INSERT INTO demo_ports
SELECT e.ip, 'eth0', 'Link to ' || d.name, e.vlan, e.attachment, e.port, false, 'up'
FROM demo_endpoints e JOIN demo_devices d ON d.ip = e.attachment
WHERE e.ip IN (SELECT ip FROM demo_devices);

INSERT INTO device_port (ip, port, name, descr, up, up_admin, type, speed,
                         vlan, pvid, remote_ip, remote_port, is_uplink)
SELECT ip, port, name, port, up, 'up', 'ethernetCsmacd',
       CASE WHEN port LIKE 'TenGigabit%' THEN '10000000000' ELSE '1000000000' END,
       vlan::text, vlan, remote_ip, remote_port, is_uplink FROM demo_ports
ON CONFLICT (port, ip) DO UPDATE SET name = EXCLUDED.name, descr = EXCLUDED.descr,
  up = EXCLUDED.up, up_admin = EXCLUDED.up_admin, type = EXCLUDED.type,
  speed = EXCLUDED.speed, vlan = EXCLUDED.vlan, pvid = EXCLUDED.pvid,
  remote_ip = EXCLUDED.remote_ip, remote_port = EXCLUDED.remote_port,
  is_uplink = EXCLUDED.is_uplink;

UPDATE device d SET num_ports = (SELECT count(*) FROM device_port p WHERE p.ip = d.ip)
WHERE d.ip IN (SELECT ip FROM demo_devices);

INSERT INTO node (mac, switch, port, vlan, active, time_first, time_recent, time_last)
SELECT mac, attachment, port, vlan::text, true, now() - interval '7 days', now(), now()
FROM demo_endpoints
ON CONFLICT (mac, switch, port, vlan) DO UPDATE SET active = true,
  time_recent = EXCLUDED.time_recent, time_last = EXCLUDED.time_last;

INSERT INTO node_ip (mac, ip, dns, active, time_first, time_last)
SELECT mac, ip, name || '.blade-runner.example.test', true, now() - interval '7 days', now()
FROM demo_endpoints
ON CONFLICT (mac, ip, vrf) DO UPDATE SET dns = EXCLUDED.dns, active = true,
  time_last = EXCLUDED.time_last;
COMMIT;
