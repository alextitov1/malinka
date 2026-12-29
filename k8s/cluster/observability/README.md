TODO

- pi in memory logs
- Kubernetes API and etcd tracing: etcd on malinka3 is already slow.

# Observability stack

![observability-stack](../../../docs/pics/observability-stack.svg)

# Loki

**Loki** - log storage; Browse logs in Grafana

[Fluent Bit](#fluent-bit) collects the logs and sends them to Loki.

**Installation**

**1. Add the Grafana Community Helm Repository**
```bash
helm repo add grafana-community https://grafana-community.github.io/helm-charts
helm repo update
```

**2. Install Loki**
```bash
helm upgrade --install loki grafana-community/loki \
  --namespace monitoring \
  --create-namespace \
  --version 22.8.0 \
  -f k8s/cluster/observability/values-loki.yaml
```

**3. Add the Grafana datasource**
```bash
kubectl apply -f k8s/cluster/observability/grafana-datasources.yaml
```

## Fluent Bit

**Fluent Bit** - log collector.

Installed as two Helm releases:

- `fluent-bit-ds` runs as daemonset; collects container and node logs

- `fluent-bit-deployment` runs a single pod deployment. It collects Kubernetes events.

**Installation**

**1. Add the Fluent Helm Repository**
```bash
helm repo add fluent https://fluent.github.io/helm-charts
helm repo update
```

**2. Install Fluent Bit**
```bash
helm upgrade --install fluent-bit-ds fluent/fluent-bit \
  --namespace monitoring \
  --version 0.59.1 \
  -f k8s/cluster/observability/values-fluent-bit-ds.yaml

helm upgrade --install fluent-bit-deployment fluent/fluent-bit \
  --namespace monitoring \
  --version 0.59.1 \
  -f k8s/cluster/observability/values-fluent-bit-deployment.yaml
```

# Tempo

**Tempo** - trace storage; Browse traces in Grafana

Apps send traces to Tempo with OpenTelemetry (OTLP). It works inside the cluster only and has no login:

- gRPC: `tempo.monitoring.svc:4317`

- HTTP: `http://tempo.monitoring.svc:4318`

Trace sources:

- Grafana: `tracing.opentelemetry` in `value-kube-prometheus-stack.yaml`

- Kong: every request, see [opentelemetry-plugin.yaml](../kong/opentelemetry-plugin.yaml)

**Installation**

**1. Install Tempo**

Uses the Grafana Community Helm repository, added in [Loki](#loki).

```bash
helm upgrade --install tempo grafana-community/tempo \
  --namespace monitoring \
  --version 3.2.2 \
  -f k8s/cluster/observability/values-tempo.yaml
```

**2. Add the Grafana datasource**

The file holds the Loki, Tempo and Ceph dashboard datasources.

```bash
kubectl apply -f k8s/cluster/observability/grafana-datasources.yaml
```

**Find traces**

In Grafana, open Explore, select Tempo and run a TraceQL query:

- `{resource.service.name="grafana"}` - all Grafana traces

- `{resource.service.name="kong" && span.http.host="cloud.k.4esnok.su"}` - requests to one site

- `{duration > 1s}` - slow spans

New traces appear in search after about a minute.

**Metrics from traces**

Tempo counts requests and their times, per site, and sends the numbers to Prometheus (`metricsGenerator` in `values-tempo.yaml`). Prometheus accepts them because of `enableRemoteWriteReceiver` in `value-kube-prometheus-stack.yaml`.


# Prometheus and Grafana

**Prometheus** - metrics storage; Browse metrics in Grafana

Installed as one Helm release, `prometheus-stack` (chart `kube-prometheus-stack`):

- Prometheus Operator: sets up monitoring from Kubernetes resources such as `ServiceMonitor` and `PodMonitor`

- Prometheus: collects and stores metrics

- Grafana: dashboards, with a set for Kubernetes included

- Alertmanager: routes alerts; default Kubernetes alert rules are included

- kube-state-metrics: state of pods, deployments and other cluster objects (deployments, queries kube api and expose metrics to Prometheus)

- Node Exporter: CPU, memory and disk metrics of the nodes

Web pages, open from the home LAN only:

- Grafana: `https://grafana.k.4esnok.su`

- Prometheus: `https://prometheus.k.4esnok.su`, no login

- Alertmanager: `https://alertmanager.k.4esnok.su`, no login

**Installation**

**1. Add the Prometheus Community Helm Repository**
```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo update
```

**2. Prepare the `monitoring` namespace**

```bash
kubectl apply -f k8s/cluster/observability/kong-plugin.yaml
```

**3. Install the stack**
```bash
helm upgrade --install prometheus-stack prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --create-namespace \
  --version 96.2.1 \
  -f k8s/cluster/observability/value-kube-prometheus-stack.yaml
```

## Grafana dashboards


**Deploy**

```bash
# Preview the changes
kubectl diff --server-side -k k8s/cluster/observability/grafana-dashboards

# Apply
kubectl apply --server-side -k k8s/cluster/observability/grafana-dashboards
```

`--server-side` is required: `ceph-node-exporter.json` is too big for a normal `kubectl apply`.

`-k` uses Kustomize. [kustomization.yaml](grafana-dashboards/kustomization.yaml) turns each JSON file into a ConfigMap that Grafana loads.


```bash
kubectl apply -f k8s/cluster/observability/grafana-datasources.yaml
```

**Add a dashboard**

1. Export the dashboard from Grafana as JSON and save it as `grafana-dashboards/<folder>-<name>.json`. Its `uid` must be unique.

2. Add it to `configMapGenerator` in `kustomization.yaml`:

```yaml
  - name: hardware-dashboard-fans
    files: [hardware-fans.json]
    options: {annotations: {grafana_folder: Hardware}}
```

3. Deploy.

**Change a dashboard**

Edit the JSON file and deploy. Grafana does not let you save changes to these dashboards: edit in Grafana, export the JSON and put it into the file.

**Remove or rename a dashboard**

`kubectl apply` does not delete old ConfigMaps. After you update the files, delete the old one:

```bash
kubectl delete configmap -n monitoring <folder>-dashboard-<name>
```

A removed dashboard stays in Grafana (`disableDelete: true` in the Helm values), so delete it there too.

