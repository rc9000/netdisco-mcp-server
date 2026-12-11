#!/usr/bin/env bash
# Exercise the published entry point without a Netdisco deployment.
set -euo pipefail
image=${1:?supply the published image reference}
container=$(docker run -d --user 1000780001:0 --read-only --cap-drop ALL \
  --security-opt no-new-privileges -p 127.0.0.1::8000 -e MCP_HOST=0.0.0.0 \
  -e NETDISCO_URL=https://netdisco.example.org -e NETDISCO_API_KEY=test \
  -e MCP_BEARER_TOKEN=test "$image")
trap 'docker rm -f "$container" >/dev/null' EXIT
address=$(docker port "$container" 8000/tcp)
curl --retry 15 --retry-delay 1 --retry-all-errors --fail --silent --show-error \
  -H 'Authorization: Bearer test' -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}' \
  "http://$address/mcp" | jq -e 'any(.result.tools[]; .name == "device_ports")'
