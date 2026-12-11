# Run the Netdisco MCP server on OpenShift

Deploy the MCP server into the project that already runs the Netdisco web/API pod. MCP clients connect to the new `netdisco-mcp` Service on port 8000. The MCP server reaches Netdisco through its existing Service DNS name. The deployment runs with the UID assigned by OpenShift, a read-only root filesystem, and zero Linux capabilities. It needs no writable volume or special SCC grant.

## Find the Netdisco Service

Select the project and inspect the Service that fronts the Netdisco web pod.

```sh
oc project YOUR_PROJECT
oc get services
oc describe service netdisco-web
```

The example below assumes Service `netdisco-web`, Service port `5000`, and a populated endpoint. Substitute the actual Service name and **Service port** from your project. If the pod has no Service, expose its Deployment first, for example with `oc expose deployment/netdisco-web --port=5000 --target-port=5000`. Set the URL to Netdisco's installation root, including any installation prefix. The MCP server appends `/api/v1/` itself.

## Supply credentials and select the image

Create two files outside the repository using your secret manager. Put the Netdisco API-role account's key in one file and a separate random bearer token for MCP clients in the other. Each file must contain only the value, with no trailing newline. Import them into the current project.

```sh
oc create secret generic netdisco-mcp-credentials \
  --from-file=NETDISCO_API_KEY=/secure/path/netdisco-api-key \
  --from-file=MCP_BEARER_TOKEN=/secure/path/mcp-bearer-token
```

Set the service URL and choose an image. For a repeatable rollout, replace `:latest` with `@sha256:<published manifest digest>` from the GitHub package.

```sh
export NETDISCO_URL=http://netdisco-web:5000
export MCP_IMAGE=ghcr.io/rc9000/netdisco-mcp-server:latest
```

For a private GHCR package, create a pull secret from a Docker config authenticated to `ghcr.io` with package read access. Add `imagePullSecrets: [{name: ghcr-pull}]` under `spec.template.spec` in the Deployment below.

```sh
oc create secret generic ghcr-pull --type=kubernetes.io/dockerconfigjson \
  --from-file=.dockerconfigjson=/secure/path/docker-config.json
```

## Deploy the server and its internal Service

Run this in the shell where you set the two variables.

```sh
oc apply -f - <<EOF
apiVersion: apps/v1
kind: Deployment
metadata:
  name: netdisco-mcp
spec:
  replicas: 1
  selector:
    matchLabels: {app: netdisco-mcp}
  template:
    metadata:
      labels: {app: netdisco-mcp}
    spec:
      automountServiceAccountToken: false
      securityContext:
        runAsNonRoot: true
        seccompProfile: {type: RuntimeDefault}
      containers:
        - name: mcp
          image: "${MCP_IMAGE}"
          securityContext:
            readOnlyRootFilesystem: true
            allowPrivilegeEscalation: false
            capabilities: {drop: ["ALL"]}
          ports:
            - {name: http, containerPort: 8000}
          env:
            - {name: MCP_HOST, value: "0.0.0.0"}
            - {name: NETDISCO_URL, value: "${NETDISCO_URL}"}
          envFrom:
            - secretRef: {name: netdisco-mcp-credentials}
          readinessProbe:
            tcpSocket: {port: http}
---
apiVersion: v1
kind: Service
metadata:
  name: netdisco-mcp
spec:
  selector: {app: netdisco-mcp}
  ports:
    - {name: http, port: 8000, targetPort: http}
EOF
oc rollout status deployment/netdisco-mcp
oc exec deployment/netdisco-mcp -- id -u
```

The last command should print a nonzero UID from the namespace's allocated range. If the project enforces NetworkPolicies, allow MCP client traffic to port 8000, DNS resolution from the MCP pod, and traffic from the MCP pod to the Netdisco web pod on its target port. If Netdisco serves HTTPS with a private CA, mount the CA bundle read-only from a ConfigMap and set `NETDISCO_CA_FILE` to its mounted file path.

## Verify a lookup

An in-project MCP client can use Streamable HTTP at `http://netdisco-mcp:8000/mcp` with the header `Authorization: Bearer <MCP_BEARER_TOKEN>`. To test from your workstation without creating an external Route, run this in a separate terminal.

```sh
oc port-forward service/netdisco-mcp 8000:8000
```

Load the client token, then call a tool that reads the upstream Netdisco API. Replace `YOUR_SWITCH_NAME` with a known inventory name. The response should include that device's ports. An HTTP 401 from the MCP endpoint indicates a client bearer-token problem. An error in the tool result mentioning upstream HTTP 401 or 403 points to the Netdisco API key or account permissions.

```sh
MCP_BEARER_TOKEN=$(cat /secure/path/mcp-bearer-token)
curl --fail-with-body -sS http://127.0.0.1:8000/mcp \
  -H "Authorization: Bearer ${MCP_BEARER_TOKEN}" \
  -H 'Accept: application/json, text/event-stream' \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"device_ports","arguments":{"device":"YOUR_SWITCH_NAME"}}}'
```
