# NTP-Status-Page

![License](https://img.shields.io/badge/license-MPL--2.0-blue)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![Code Style](https://img.shields.io/badge/code%20style-ruff-000000)
[![Support me on GitHub](https://img.shields.io/github/sponsors/brwyatt?label=GitHub%20Sponsors)](https://github.com/sponsors/brwyatt)

A status web page and monitoring API for NTP servers.

Designed to make monitoring Stratum 2 NTP servers easier by displaying current NTP server time and status (including peer and upstream statistics) in a human-friendly UI, alongside exposing API endpoints suitable for monitoring systems like Home Assistant, Prometheus, and Grafana.

## 🚀 Key Features (Planned)

*   **Daemon Agnostic Architecture**: Initially targeting **Chrony**, with an abstraction layer designed to easily support other NTP daemons in the future.
*   **High Performance / Low Overhead**: Polling runs in the background and stores data in a configurable in-memory ring buffer (e.g. 5 minutes). Incoming API and web requests are served directly from this buffer rather than triggering real-time calls to the underlying NTP daemon.
*   **Host and VIP Awareness**: Responses include the current hostname and the IP address serving the request. This is particularly useful in environments using `keepalived` and VIPs to distribute traffic across a pool of NTP servers, making it clear which physical host answered a given request.
*   **Modern API**: Exposes normalized health and status metrics for external monitoring tools.


## ⚙️ Configuration

The application uses `pydantic-settings` to manage configuration. You can configure the application using environment variables (prefixed with `NTP_`) or by placing a `.env` file in the working directory.

| Environment Variable | Default Value | Description |
| :--- | :--- | :--- |
| `NTP_HOST` | `0.0.0.0` | The host IP to bind the web server to. |
| `NTP_PORT` | `8000` | The port to bind the web server to. |
| `NTP_BACKEND` | `chrony` | The NTP daemon backend to use (currently only `chrony` is supported). |
| `NTP_CHRONY_USE_SUDO` | `False` | Set to `True` if `chronyc` commands require sudo privileges. |
| `NTP_CHRONY_TIMEOUT` | `2.0` | Timeout in seconds for `chronyc` command execution. |
| `NTP_POLL_INTERVAL_SEC` | `10` | The interval (in seconds) at which the background collector polls the NTP daemon. |
| `NTP_HISTORY_MINUTES` | `60` | How many minutes of historical data to retain in storage. |
| `NTP_STORAGE_TYPE` | `memory` | The storage backend to use for metrics (`memory` or `sqlite`). |
| `NTP_STORAGE_PATH` | `:memory:` | The path for SQLite storage. If `storage_type` is `memory`, this is ignored. Use an absolute path (e.g., `/dev/shm/ntp_status.db`) for persistent or shared-memory SQLite storage. |

### Example `.env` file
```env
NTP_PORT=8080
NTP_POLL_INTERVAL_SEC=5
NTP_HISTORY_MINUTES=120
NTP_STORAGE_TYPE=sqlite
NTP_STORAGE_PATH=/dev/shm/ntp_status.db
```

## 🤝 Contributing

Contributions are welcome! If you use AI tools to contribute, please read [AGENTS.md](AGENTS.md) and the [AI Disclosure](#-ai-disclosure) below.

## 🤖 AI Disclosure

LLM-based coding assistants were used extensively in building this project, and most of the code was written with their help. This is **AI-assisted development, not unreviewed generated output**.

*   **Design and direction are human.** The architecture, the trade-offs, and what gets built are decided by the maintainer. The tools accelerate implementation.
*   **Every change is reviewed by a human who owns it.** Nothing lands in `main` without a person reading it, understanding it, and accepting responsibility for it. That accountability can't be delegated to a tool.
*   **Tests and CI apply equally to all code**, regardless of how it was written.

Contributors who use AI tools are held to the same standard. The rules for agents are in [AGENTS.md](AGENTS.md): either an IDE assistant whose changes a human reviews and commits personally, or an autonomous agent working on its own clearly-identified branch whose work a human reviews and signs off on.

If you find a bug, it's the maintainer's bug, not the tool's. Please open an issue.

## 📄 License

This project is licensed under the **Mozilla Public License 2.0** (MPL-2.0). See the [LICENSE](LICENSE) file for details.

## 🔒 Security Considerations: Cluster View Proxy

When configured with `NTP_CLUSTER_NODES`, the application acts as an HTTP proxy to aggregate data from peer NTP servers. To minimize security risks and deal with self-signed or unavailable certificates across homelab environments, it uses the following fallback strategy when contacting peers:
1. **`https://{hostname}` (Verified SSL)**: If reverse DNS successfully resolves the peer's IP to a hostname, it tries HTTPS verifying the SSL certificate.
2. **`http://{ip}`**: Falls back to standard HTTP on port 80.
3. **`http://{ip}:8000`**: Finally, falls back to HTTP on port 8000 (often used in local development/direct backend binds).

**Security Implications**:
- **SSRF (Server-Side Request Forgery)**: The proxy endpoint restricts requests *only* to IPs explicitly configured in `NTP_CLUSTER_NODES` or discovered via NTP peer associations (`chronyc sources`). It will refuse to proxy requests to any arbitrary IP.
- **Unencrypted Fallback**: Because nodes in local homelabs may not have valid certificates for bare IPs, the proxy intentionally falls back to unencrypted HTTP. Do not run this across untrusted networks where intercepting NTP status data could be sensitive.
