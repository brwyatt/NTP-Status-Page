## Description
Please include a summary of the change and the motivation for it.

Fixes # (issue)

## Checklist

- [ ] `ruff check`, `ruff format --check`, and `pytest` pass locally
- [ ] Docs (README / `docs/`) updated if behavior changed
- [ ] Daemon-specific logic stays inside `backends/`; everything above it uses the normalized models
- [ ] Requests are served from the collector buffer and never call the daemon CLI

### AI-Assisted Changes
- [ ] N/A: no AI/LLM assistance was used in this PR
- [ ] I have reviewed every line of any AI-generated code in this PR, understand it, and take responsibility for it (see [AGENTS.md](AGENTS.md))
- [ ] The most recent commit in this PR is authored by a human
