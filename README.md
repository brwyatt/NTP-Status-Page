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
