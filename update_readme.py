import re

with open("README.md", "r") as f:
    content = f.read()

config_section = """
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
"""

# Insert before Contributing
content = content.replace("## 🤝 Contributing", config_section + "\n## 🤝 Contributing")

with open("README.md", "w") as f:
    f.write(content)
