# Netdisco MCP server

A read-only MCP server backed by Netdisco's REST API. Its core features are:

- **Device information:** find a device by IP, name, or search term and show its details.
- **Device ports:** list the ports of a matching device.
- **MAC search:** show switch-port sightings and related details for a MAC address.
- **IP search:** find IP-to-MAC records and look up each MAC's port sightings.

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

## Try it with Docker Compose

This disposable demo follows the [Netdisco Docker deployment](https://github.com/netdisco/netdisco-docker) and starts PostgreSQL, Netdisco's schema initializer, web and backend services, a seed job, and this MCP server. It uses public, hardcoded credentials and enables Netdisco's guest admin UI. Both published ports bind to localhost; use the demo only on a trusted machine.

```sh
docker compose up -d --build
# Wait for Netdisco's initial database setup, then exercise all four tools:
docker compose --profile check run --rm smoke
```

Open the Netdisco UI at http://localhost:5000. Configure an MCP client to use `http://localhost:8000/mcp` with `Authorization: Bearer demo-mcp-token`. The fixed Netdisco API key is `0123456789abcdef0123456789abcdef`; it is already configured in the MCP container.

Try `device_info` or `device_ports` with `demo-switch` (192.0.2.10), `search_mac` with `00:11:22:33:44:55`, or `search_ip` with `192.0.2.42`. The seeded workstation appears on `GigabitEthernet1/0/1`. To inspect startup failures, run `docker compose logs netdisco-db-init netdisco-seed netdisco-web mcp`.

Stop the stack with `docker compose down`. Its database persists in a named volume; `docker compose down -v` deletes the demo database and resets it on the next startup. This demo uses HTTP on localhost and between containers; use HTTPS and real secrets for any non-demo deployment.

### Chat with the demo

The Compose stack also starts [Open WebUI](https://docs.openwebui.com/features/extensibility/mcp/) at http://localhost:3000 and an Ollama server running `qwen2.5:1.5b`, a small tool-capable CPU model. The first start downloads about 1 GB for the model, in addition to the container images; allow time and disk space. Watch progress with `docker compose logs -f ollama-pull`. Model files and Open WebUI settings persist in named volumes.

Open a new chat, select `qwen2.5:1.5b`, and enable **Netdisco** under **+ → Tools** in the chat composer. Ask, for example, “Use Netdisco to find which switch port IP 192.0.2.42 is on.” The Netdisco MCP connection and its demo bearer token are preconfigured on the first Open WebUI start. If it is missing, add it under **Settings → Integrations → External Tool Servers** as **MCP (Streamable HTTP)** with URL `http://mcp:8000/mcp` and Bearer token `demo-mcp-token` (the URL is reached from the container). Open WebUI stores integration settings in its volume, so an existing configuration can override the initial environment setting.

The small model is intended for a quick CPU-only trial and may be slow or choose tools unreliably; retry with a direct request or select a larger tool-capable Ollama model if needed. Open WebUI runs without login in this demo and its port is published only on localhost. `docker compose down -v` also deletes chats, settings, and downloaded models.
