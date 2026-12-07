-- Public demo credentials. Re-running this seed updates only the demo rows.
BEGIN;
INSERT INTO users (username, token, token_from, token_no_expire, fullname)
VALUES ('mcp-demo', '0123456789abcdef0123456789abcdef',
        extract(epoch FROM now())::integer, true, 'MCP demo API user')
ON CONFLICT (username) DO UPDATE SET token = EXCLUDED.token,
  token_from = EXCLUDED.token_from, token_no_expire = true;

INSERT INTO device (ip, name, dns, description, location, vendor, model, os, os_ver,
                    serial, layers, last_discover, last_macsuck, last_arpnip)
VALUES ('192.0.2.10', 'demo-switch', 'demo-switch.example.test',
        'Demo access switch', 'Demo office', 'Example Networks', 'EX-24',
        'ExampleOS', '1.0', 'DEMO-SW-001', '01000010', now(), now(), now())
ON CONFLICT (ip) DO UPDATE SET name = EXCLUDED.name, dns = EXCLUDED.dns,
  description = EXCLUDED.description, location = EXCLUDED.location,
  vendor = EXCLUDED.vendor, model = EXCLUDED.model, os = EXCLUDED.os,
  os_ver = EXCLUDED.os_ver, serial = EXCLUDED.serial,
  last_discover = EXCLUDED.last_discover, last_macsuck = EXCLUDED.last_macsuck,
  last_arpnip = EXCLUDED.last_arpnip;

-- The device_ip primary key gained a VRF column in recent Netdisco releases.
DELETE FROM device_ip WHERE ip = '192.0.2.10' AND alias = '192.0.2.10';
INSERT INTO device_ip (ip, alias, dns)
VALUES ('192.0.2.10', '192.0.2.10', 'demo-switch.example.test');

INSERT INTO device_port (ip, port, name, descr, up, up_admin, type, speed, vlan, pvid)
VALUES ('192.0.2.10', 'GigabitEthernet1/0/1', 'Demo workstation', 'GigabitEthernet1/0/1', 'up', 'up', 'ethernetCsmacd', '1000000000', '10', 10),
       ('192.0.2.10', 'GigabitEthernet1/0/2', 'Spare desk', 'GigabitEthernet1/0/2', 'down', 'up', 'ethernetCsmacd', '1000000000', '10', 10)
ON CONFLICT (port, ip) DO UPDATE SET name = EXCLUDED.name, descr = EXCLUDED.descr,
  up = EXCLUDED.up, up_admin = EXCLUDED.up_admin, type = EXCLUDED.type,
  speed = EXCLUDED.speed, vlan = EXCLUDED.vlan, pvid = EXCLUDED.pvid;

INSERT INTO node (mac, switch, port, vlan, active, time_first, time_recent, time_last)
VALUES ('00:11:22:33:44:55', '192.0.2.10', 'GigabitEthernet1/0/1', '10', true,
        now() - interval '7 days', now(), now())
ON CONFLICT (mac, switch, port, vlan) DO UPDATE SET active = true,
  time_recent = EXCLUDED.time_recent, time_last = EXCLUDED.time_last;

INSERT INTO node_ip (mac, ip, dns, active, time_first, time_last)
VALUES ('00:11:22:33:44:55', '192.0.2.42', 'demo-workstation.example.test', true,
        now() - interval '7 days', now())
ON CONFLICT (mac, ip, vrf) DO UPDATE SET dns = EXCLUDED.dns, active = true,
  time_last = EXCLUDED.time_last;
COMMIT;
