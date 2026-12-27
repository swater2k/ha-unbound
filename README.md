<p align="center">
  <img src="custom_components/unbound/brand/icon@2x.png" alt="Unbound integration icon" width="128">
</p>

<h1 align="center">Unbound DNS for Home Assistant</h1>

<p align="center">
  <a href="https://github.com/hacs/integration"><img src="https://img.shields.io/badge/HACS-Custom-41BDF5.svg" alt="HACS Custom"></a>
  <a href="https://github.com/swater2k/ha-unbound/releases"><img src="https://img.shields.io/github/v/release/swater2k/ha-unbound" alt="Release"></a>
</p>

A custom integration that brings a self-hosted [Unbound](https://nlnetlabs.nl/projects/unbound/) resolver into Home Assistant. It shows queries, cache hit rate, response times, answer codes, DNSSEC validation, cache sizes and process status.

Unbound has no HTTP API. Thus, the integration uses the `unbound-control` protocol with TLS and a client certificate. This is the same protocol that the command line tool uses. You do not install software on the Unbound host.

> [!NOTE]
> Community project, not affiliated with NLnet Labs.

## Features

- **Traffic**: queries per 5 min and per hour, cache hit rate, cache misses, prefetches
- **Health**: SERVFAIL, NXDOMAIN, REFUSED, rate limited and unwanted queries, request list overflows
- **DNSSEC**: validated answers, bogus answers and RRsets, plus a problem binary sensor
- **Latency**: median and p95 response time over the last hour, calculated from Unbound's own histogram
- **Caches**: message, RRset, infra and key cache entries, memory usage
- **Process**: version, modules, thread count, start time
- **Optional buttons**: flush the cache and reload the configuration
- Fully local polling, no cloud, no extra service on the DNS host

## Requirements

- Home Assistant **2026.2** or newer
- Unbound **1.13** or newer with remote control enabled (tested with **1.22.0**)
- Network access from Home Assistant to the control port (default `8953`)

## Unbound configuration

Create the certificates one time:

```bash
unbound-control-setup
```

Enable remote control over TCP:

```yaml
# /etc/unbound/unbound.conf.d/remote-control.conf
remote-control:
  control-enable: yes
  # The TCP interface MUST be listed first. If a Unix socket comes first,
  # Unbound silently disables TLS and the port becomes unauthenticated.
  control-interface: 192.168.1.10
  control-port: 8953
  control-use-cert: yes
  server-key-file: "/etc/unbound/unbound_server.key"
  server-cert-file: "/etc/unbound/unbound_server.pem"
  control-key-file: "/etc/unbound/unbound_control.key"
  control-cert-file: "/etc/unbound/unbound_control.pem"
  # keeps the local socket working for the unbound-control command
  control-interface: /run/unbound.ctl
```

Enable extended statistics, otherwise query types, answer codes and DNSSEC counters are missing:

```yaml
# /etc/unbound/unbound.conf.d/statistics.conf
server:
  extended-statistics: yes
  statistics-cumulative: no
  statistics-interval: 0
```

```bash
unbound-checkconf && systemctl restart unbound
unbound-control status
```

The `options:` line must contain **`control(ssl)`**. If it says `control(namedpipe)` or warns about plain transfer, the TCP interface is not listed first.

> [!IMPORTANT]
> The control channel can change zones and forwarders and can stop the resolver. Restrict port 8953 to the Home Assistant host with a firewall rule and never expose it publicly.

## Installation

1. HACS → ⋮ → **Custom repositories** → add `https://github.com/swater2k/ha-unbound`, type **Integration**
2. Download **Unbound DNS** and restart Home Assistant
3. **Settings → Devices & services → Add integration → Unbound DNS**

Manual alternative: copy `custom_components/unbound` into your `custom_components` folder and restart.

## Setup

| Field | Default | Description |
|---|---|---|
| Host | – | IP address or hostname of the Unbound server |
| Control port | `8953` | Value of `control-port` |
| Use TLS with client certificate | on | Turn off only if `control-use-cert: no` |
| Server certificate | – | Content of `unbound_server.pem` |
| Client certificate | – | Content of `unbound_control.pem` |
| Client key | – | Content of `unbound_control.key` |

Paste the full file content of each certificate, including the `BEGIN` and `END` lines. Read them on the Unbound host with `cat /etc/unbound/unbound_server.pem`. The integration validates the connection before saving, and hides the key in diagnostics downloads.

The integration uses the server certificate to identify the resolver. It does not check the hostname. The certificates are for the name `unbound` and not for an IP address.

### Options

| Option | Default | Description |
|---|---|---|
| Polling interval | `30 s` | Time between two polls (10–300 s) |
| Allow control commands | off | Adds the flush cache and reload buttons |

## Entities

By default, entities with ✗ are off. You can enable them in the entity settings.

### Traffic

| Entity | Type | Default |
|---|---|---|
| Queries (5 min), all query types as attributes | sensor | ✓ |
| Queries (1 h) | sensor | ✓ |
| Cache hit rate (5 min) | sensor (%) | ✓ |
| Cache hit rate (since start) | sensor (%) | ✗ |
| Queries total | sensor (total increasing) | ✓ |
| Cache hits, cache misses, prefetches, expired answers, recursive replies | sensor (total increasing) | ✗ |
| Queries over TCP / TLS / IPv6, queries by type A, AAAA, HTTPS, PTR | sensor (total increasing) | ✗ |

### Health & DNSSEC

| Entity | Type | Default |
|---|---|---|
| SERVFAIL (1 h), NXDOMAIN, rate limited queries, unwanted replies, request list exceeded | sensor | ✓ |
| NOERROR, REFUSED, FORMERR, NODATA, SERVFAIL total, unwanted queries, request list overwritten | sensor (total increasing) | ✗ |
| DNSSEC validated | sensor (total increasing) | ✓ |
| DNSSEC failures (24 h) | sensor | ✓ |
| DNSSEC bogus answers / RRsets | sensor (total increasing) | ✗ |
| DNSSEC problem | binary sensor (problem) | ✓ |
| Reachable | binary sensor (connectivity) | ✓ |

### Performance & caches

| Entity | Type | Default |
|---|---|---|
| Response time median (1 h), response time p95 (1 h) | sensor (ms) | ✓ |
| Average and median recursion time | sensor (ms) | ✗ |
| Request list entries | sensor | ✓ |
| Request list maximum | sensor | ✗ |
| Message cache entries, RRset cache entries | sensor | ✓ |
| Infra cache entries, key cache entries | sensor | ✗ |
| Memory usage | sensor (diagnostic) | ✓ |
| Memory of RRset and message cache | sensor (diagnostic) | ✗ |
| Started, version (modules and threads as attributes) | sensor (diagnostic) | ✓ |

### Buttons

These buttons exist only if you permit control commands in the options.

| Entity | Command |
|---|---|
| Flush cache | `flush_zone .` |
| Reload configuration | `reload` |

## Notes

- **Rolling windows** (5 min, 1 h, 24 h) stay in memory. After a restart of Home Assistant, they are not complete until the window time is over. If Unbound starts again, its counters start at zero. The integration corrects this.
- **Response time percentiles** are estimates. The integration calculates them from the 40 histogram classes of Unbound.
- The integration reads with `stats_noreset`, so it never clears counters other tools rely on.
- **Average recursion time** starts when the Unbound process starts. It does not use a time window.

## Removal

1. **Settings → Devices & services → Unbound DNS → ⋮ → Delete**
2. Remove the repository in HACS and restart Home Assistant
3. Optionally revert the `remote-control` block in Unbound

## Troubleshooting

- **"Control channel not reachable"**: check the port and firewall, and that `control-interface` with the IP address comes before the Unix socket.
- **"Connected, but the answer is not Unbound statistics"**: the port answers, but is not Unbound's control channel.
- **"Certificate or key is missing"**: paste the file content including the `BEGIN` and `END` lines.
- **Missing sensors for query types or answer codes**: `extended-statistics: yes` is not active.
- **Diagnostics**: Settings → Devices & services → Unbound DNS → ⋮ → Download diagnostics. The file does not contain the host or the certificates.

```yaml
logger:
  logs:
    custom_components.unbound: debug
```

## License

[MIT](LICENSE)
