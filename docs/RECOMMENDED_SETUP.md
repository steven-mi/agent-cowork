# Recommended setup

Run **Agent Cowork** on one always-on machine (for example a Mac Mini), then open the UI from your laptop and phone over a private mesh VPN such as [Tailscale](https://tailscale.com/).

## Why

Harness CLIs, configs, secrets, budgets, and chat history live on the host. Phones and laptops only need a browser — they do not each need Claude Code, Codex, Cursor, or Antigravity installed.

## High-level steps

1. **Install Tailscale** on the always-on host and on every client device. Sign in to the same tailnet. See [Tailscale’s install guides](https://tailscale.com/download).
2. **Install Agent Cowork on the host** (Mac Mini, home server, etc.):

   ```bash
   uvx --from git+https://github.com/steven-mi/agent-cowork uad serve
   ```

   Or keep it on `PATH`: `uv tool install git+https://github.com/steven-mi/agent-cowork`, then `uad serve`.
3. **Reach the UI from other devices** using one of the bind options below (default listen address is localhost-only).

## Localhost vs Tailscale (important)

`uad serve` defaults to **`--host 127.0.0.1`** — only that machine can open the UI. There is **no built-in auth**, so do not expose the port to the public internet.

### Option A — Tailscale Serve (recommended)

Keep the default localhost bind and let Tailscale publish it on your private network:

```bash
# On the host
uvx --from git+https://github.com/steven-mi/agent-cowork uad serve --no-open
# In another terminal (or as a service)
tailscale serve 8787
```

Then open the URL Tailscale prints (or `http://<host-magicdns>:8787`) from any device on the tailnet. Details: [Tailscale Serve](https://tailscale.com/kb/1242/tailscale-serve).

### Option B — Bind to the Tailscale IP

Listen only on the host’s Tailscale address (still not public internet):

```bash
# On the host — replace with `tailscale ip -4`
uvx --from git+https://github.com/steven-mi/agent-cowork uad serve --host 100.x.y.z --no-open
```

From other devices: `http://100.x.y.z:8787` or `http://<host-magicdns>:8787`.

Avoid `--host 0.0.0.0` unless you also lock the port down with a firewall to Tailscale (or equivalent) only.

## Tips

- Useful flags: `--port 8787`, `--no-open`, `--host …`
- Data stays on the host under `~/.agent-cowork/`
- Same pattern works with other private mesh VPNs; Tailscale is the documented path here
