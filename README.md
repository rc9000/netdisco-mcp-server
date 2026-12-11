# Netdisco MCP server

A read-only MCP server backed by Netdisco's REST API. Its core features are:

- **Device information:** find a device by IP, name, or search term and show its details.
- **Device ports:** list the ports of a matching device.
- **MAC search:** show switch-port sightings and related details for a MAC address.
- **IP search:** find IP-to-MAC records and look up each MAC's port sightings.

- **Fuzzy search:** `search_device`, `search_node`, `search_port`, and `search_vlan` expose all four Search APIs and their filters. New search tools return upstream data under `results`.
- **Combined search:** `all_netdisco_search(q="origami")` runs device, node, and VLAN searches concurrently with the same query. It returns `results.device` (list), `results.node` (object), and `results.vlan` (list), preserving each API's data and any overlapping matches. Node partial matching and port context are enabled; `archived=true` includes historical node records. `status` is `ok`, `partial`, or `error`; failed categories are null with messages in `errors`, while successful empty categories mean no matches. Port search is not included.
- **Object reads:** 29 `get_*` tools expose every GET in the API's Objects section. These use exact identifiers and return upstream JSON under `results`.

### Netdisco context for clients

Server initialization instructions explain that **devices** are infrastructure
Netdisco discovers/manages through SNMP and other networking protocols, while
**nodes** are endpoints such as PCs and printers observed through MAC tables and
IP-to-MAC mappings. Relevant tool descriptions repeat this guidance. The same
reference is available as the MCP resource `netdisco://guide`, including how to
follow node sightings to a switch and port and use search results for object GETs.
Clients decide whether to include server instructions or retrieve resources;
the guidance in tool descriptions is available during tool discovery.

### Search queries

The tools follow the [Netdisco API specification](https://netdisco-demo-jyxhs.ondigitalocean.app/swagger-ui/).
Fuzzy means partial/wildcard matching, not spelling correction; the rules differ by endpoint.

| Tool | What `q` accepts |
| --- | --- |
| `search_device` | Partial device contact, serial, chassis ID, module serials, location, name, description, DNS, or any IP alias. Additional filters support IP/CIDR, interface MAC, exact model/OS/version/vendor, and OSI layer. Omit `q` with a filter or both `limit` and `offset` for paginated inventory. |
| `search_node` | MAC, IPv4/IPv6, or hostname without its domain suffix. Supports SQL `%`/`_` and `*` wildcards; `partial=true` by default adds partial matching without wildcards. Includes optional archived/date-range, vendor, device-port MAC, and topology-context filters. |
| `search_port` | Port name/label, VLAN number, or interface MAC. Partial text matching defaults on; `descr=true` also searches interface descriptions/identifiers. Supports uplink and Ethernet filters. Attached-client MACs belong in `search_node`. |
| `search_vlan` | VLAN name or numeric ID. Returns devices carrying the VLAN; no partial-match flag is documented. |

### From a search to an object GET

Searches discover identifiers; object tools retrieve records using those identifiers:

```text
search_device(q="bradbury")
  -> results[].ip = "203.0.113.1" (choose the intended match)
get_device(ip="203.0.113.1")
get_device_ports(ip="203.0.113.1")
  -> results[].port = "GigabitEthernet0/5"
get_port(ip="203.0.113.1", port="GigabitEthernet0/5")
get_port_active_nodes(ip="203.0.113.1", port="GigabitEthernet0/5")
```

Use the canonical device `ip`, not an arbitrary interface alias or a client's IP.
For port lookups, use the exact `port` field, not the descriptive `name`.
`search_port` supplies `ip` and `port`; node sightings supply `switch` and `port`.
`search_vlan` finds devices; use their VLAN records to obtain numeric VLAN IDs for
`get_vlan_nodes(vlan=30)`. No GET performs fuzzy matching. The existing
`device_info` and `device_ports` helpers combine device search and GET when there
is a single match, and otherwise return candidates.

| Object tools | Records returned |
| --- | --- |
| `get_device` | Device details |
| `get_device_ports`, `get_device_device_ips` | Interfaces and IP aliases |
| `get_device_modules`, `get_device_power_modules`, `get_device_powered_ports` | Hardware modules, PoE module status/statistics, and powered ports |
| `get_device_vlans`, `get_device_port_vlans`, `get_device_vrfs` | VLANs, port VLAN memberships, and VRFs |
| `get_device_wireless_ports`, `get_device_ssids` | Wireless ports and SSIDs |
| `get_device_neighbors` | Layer-2 neighbors, with `scope` (`all`, `cloud`, `depth`), `hops`, and optional numeric `vlan` |
| `get_device_nodes`, `get_vlan_nodes` | Node records, with `active_only` and optional `include="wireless,ips,netbios,manufacturer"`; device nodes also support `port_context` |
| `get_port` | One exact interface |
| `get_port_nodes`, `get_port_active_nodes`, `get_port_nodes_with_age`, `get_port_active_nodes_with_age`, `get_port_last_node` | Port sightings and age/history variants |
| `get_port_vlans`, `get_port_port_vlans` | Port VLAN relations and membership records |
| `get_port_ssid`, `get_port_wireless` | Port SSID and wireless details |
| `get_port_power`, `get_port_neighbor`, `get_port_agg_master`, `get_port_properties`, `get_port_logs` | Port power, neighbor, aggregation master, properties, and logs |

Every tool description includes its search-to-GET steps. Missing relations may
return empty results, null, or an upstream HTTP 404 error; response shapes follow Netdisco. Only GET endpoints
are exposed—no object writes or queued jobs.

Results can contain multiple sightings, historical timestamps, and incomplete data. Device searches return candidates when ambiguous. Node searches default to active records; set `archived` to `true` to include archived records.

## Setup

Requires Python 3.10 or newer and a Netdisco account with the API role and a valid API key. Obtain an API key through Netdisco's API login or administrator. The server sends the key as a bearer token to Netdisco.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install '.[test]'
export NETDISCO_URL=https://netdisco.example.org
export NETDISCO_API_KEY='your-netdisco-api-key'
export MCP_BEARER_TOKEN='a-long-random-secret'
netdisco-mcp-server
```

`.env.example` lists optional settings; export variables in the process environment (the server does not load `.env` automatically). `NETDISCO_URL` may include Netdisco's installation path. TLS certificates are verified; set `NETDISCO_CA_FILE` to a CA bundle for a private CA. `NETDISCO_TIMEOUT` is in seconds.

The Streamable HTTP endpoint listens at `http://127.0.0.1:8000/mcp` by default. Put it behind an HTTPS reverse proxy that forwards `/mcp`, including the Authorization header, and supports streaming. Keep the backend inaccessible to untrusted networks. Configure your MCP client with the public HTTPS endpoint and `Authorization: Bearer <MCP_BEARER_TOKEN>`. This is a shared static token, separate from the Netdisco API key; it is not OAuth.

Example tool calls: `device_info({"device":"switch1"})`, `device_ports({"device":"192.0.2.10"})`, `search_mac({"mac":"00:11:22:33:44:55"})`, and `search_ip({"ip":"192.0.2.42", "archived":true})`.

Run tests with `pytest`. Core feature tests are in `tests/specification`; other tests are in `tests/other`.

## Deploy the standalone MCP container

For OpenShift, follow the [OpenShift deployment guide](README_OPENSHIFT.md).
The server supports a namespace-assigned UID and a read-only root filesystem.

GitHub Actions publishes the root Dockerfile to `ghcr.io/rc9000/netdisco-mcp-server`
on pushes to `main`. You can also run **Publish MCP image** manually on `main`.
Each build publishes `latest` and `sha-<full-commit-sha>` for Linux amd64 and arm64.
For repeatable deployments, pin the image digest. Publishing uses the repository's
automatic GitHub token with package write access. For a private package, give
the deployment account read access and log Docker in to GHCR with a classic
personal access token scoped to `read:packages`.

Supply `NETDISCO_URL`, `NETDISCO_API_KEY`, and `MCP_BEARER_TOKEN` in the
deployment environment. To serve the MCP endpoint behind a local HTTPS proxy, run

```sh
docker run -d --name netdisco-mcp --restart unless-stopped \
  -p 127.0.0.1:8000:8000 -e MCP_HOST=0.0.0.0 \
  -e NETDISCO_URL -e NETDISCO_API_KEY -e MCP_BEARER_TOKEN \
  ghcr.io/rc9000/netdisco-mcp-server:latest
```

## Try it with Docker Compose

This disposable demo follows the [Netdisco Docker deployment](https://github.com/netdisco/netdisco-docker) and starts PostgreSQL, Netdisco's schema initializer, web and backend services, a seed job, and this MCP server. It uses public, hardcoded credentials and enables Netdisco's guest admin UI. Both published ports bind to localhost; use the demo only on a trusted machine.

```sh
docker compose up -d --build
# Wait for Netdisco's initial database setup, then exercise all four tools:
docker compose --profile check run --rm smoke
```

Open the Netdisco UI at http://localhost:5050. The host uses port 5050 to avoid conflicts with macOS Control Center on port 5000; Netdisco still uses port 5000 inside Docker. Configure an MCP client to use `http://localhost:8000/mcp` with `Authorization: Bearer demo-mcp-token`. The fixed Netdisco API key is `0123456789abcdef0123456789abcdef`; it is already configured in the MCP container.

Try `device_info` or `device_ports` with `tyrell-switch` (192.0.2.10), `search_mac` with `00:11:22:33:44:55`, or `search_ip` with `192.0.2.42`. Deckard’s terminal appears on `GigabitEthernet1/0/1`. To inspect startup failures, run `docker compose logs netdisco-db-init netdisco-seed netdisco-web mcp`.

Stop the stack with `docker compose down`. Its database persists in a named volume; `docker compose down -v` deletes the demo database and resets it on the next startup. This demo uses HTTP on localhost and between containers; use HTTPS and real secrets for any non-demo deployment.

### Blade Runner demo network

The seed invents a Los Angeles network across three movie locations: three routers
connected in a triangle, two access switches, and three managed servers. Device
ports include reciprocal neighbor links, VLANs, and endpoint sightings. All IPs
use documentation ranges and all DNS names end in `.blade-runner.example.test`.

| Location / VLAN | Router | Switch | Server | Clients | Printer |
| --- | --- | --- | --- | --- | --- |
| Tyrell Pyramid / 10 (`192.0.2.0/24`) | `tyrell-router` (.1) | `tyrell-switch` (.10) | `replicant-archive` (.20) | `deckard-terminal` (.42), `rachael-terminal` (.43) | `voight-kampff-printer` (.60) |
| LAPD Headquarters / 20 (`198.51.100.0/24`) | `lapd-router` (.1) | `lapd-switch` (.10) | `esper-analysis` (.20) | `gaff-terminal` (.42), `bryant-terminal` (.43) | `retirement-report-printer` (.60) |
| Bradbury Building / 30 (`203.0.113.0/24`) | `bradbury-router` (.1) | — | `sebastian-genetics` (.20) | `pris-terminal` (.42), `roy-terminal` (.43) | `origami-printer` (.60) |

Tyrell and LAPD endpoints attach to their site's switch; Bradbury endpoints attach
directly to its router. Servers appear as devices and as nodes. The six clients and
three printers appear **only in `node` and `node_ip`**, with no `device` or
`device_ip` records. Use node searches to find them, for example
`search_ip({"ip":"203.0.113.60"})` for the origami printer. The original workstation
IP and MAC (`192.0.2.42`, `00:11:22:33:44:55`) now belong to Deckard's terminal;
the original `demo-switch` is renamed `tyrell-switch` at the same IP.

Apply the updated seed to an existing demo without deleting its database:

```sh
docker compose run --rm --no-deps netdisco-seed
```

Re-running the seed updates the same demo records. With the demo running, execute
its live Specification tests (including topology and node-only endpoint checks):

```sh
NETDISCO_DEMO_TEST=1 pytest tests/specification/test_demo_network.py
```

### Chat with the demo

The Compose stack also starts [Open WebUI](https://docs.openwebui.com/features/extensibility/mcp/) at http://localhost:3000 and an Ollama server running `qwen2.5:1.5b`, a small tool-capable CPU model. The first start downloads about 1 GB for the model, in addition to the container images; allow time and disk space. Watch progress with `docker compose logs -f ollama-pull`. Model files and Open WebUI settings persist in named volumes.

Open a new chat, select `qwen2.5:1.5b`, and enable **Netdisco** under **+ → Tools** in the chat composer. Ask, for example, “Use Netdisco to find which switch port IP 192.0.2.42 is on.” The Netdisco MCP connection and its demo bearer token are preconfigured. Inspect it under **Settings → Integrations → Tools → Connectors → Netdisco**: **MCP (Streamable HTTP)**, URL `http://mcp:8000/mcp`, Bearer token `demo-mcp-token` (the URL is reached from the container).

For reliable tool selection, set **Function Calling** to **Native** in the chat’s advanced parameters and keep **Netdisco** enabled in the composer. After changing connector settings, refresh WebUI and start a new chat. The Compose connector includes `path: ""`, a required WebUI configuration field even though MCP uses the complete URL. Verify the saved connector and discovery with `NETDISCO_DEMO_TEST=1 pytest tests/specification/test_demo_webui.py`.

The small model is intended for a quick CPU-only trial and may be slow or choose tools unreliably; retry with a direct request or select a larger tool-capable Ollama model if needed. Open WebUI runs without login in this demo and its port is published only on localhost. `docker compose down -v` also deletes chats, settings, and downloaded models.

### Use OpenAI models in WebUI

Compose also configures the OpenAI endpoint `https://api.openai.com/v1` with an
empty API key by default. Add your key to a `.env` file beside `compose.yaml`:

```dotenv
OPENAI_API_KEY=
```

Fill in the value locally; `.env` is git-ignored. Alternatively, export
`OPENAI_API_KEY` in your host shell; exported variables take precedence over
`.env`. The key is passed only to the WebUI container. A blank key leaves OpenAI
unusable, while the local Ollama model remains available.

Apply a new or changed key with:

```sh
docker compose up -d --no-deps open-webui
```

No rebuild or `down` is needed; `restart` alone does not update environment
variables. Refresh WebUI, select an OpenAI model, and enable **Netdisco** under
**+ → Tools**. Using it sends your prompts and tool results to OpenAI.

The demo sets `ENABLE_PERSISTENT_CONFIG=false` so environment-based settings
take precedence even with an existing WebUI volume. Global settings changed
through WebUI are therefore not used as persistent overrides; configure them
in Compose instead. Chats and model records remain stored in the volume.
