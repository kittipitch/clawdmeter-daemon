# Template: private setup repo section

```markdown
## Keep your own notes in a third, private repo

| Repo | Who | What |
|---|---|---|
| `smalltv-mod` | public, you clone | firmware: flash, pull, re-flash |
| `clawdmeter-daemon` | public, you clone | service: run, pull, restart |
| your own | you create, private | hostnames, MACs, SSID, calendar IDs, daemon flags, per-unit firmware version, what broke |

Real secrets (service-account JSON, tokens, `.env`) stay out of git entirely, even in a private repo.

```bash
cd smalltv-mod          && git pull   # then re-flash
cd ../clawdmeter-daemon && git pull   # then restart the service
```
```
