# Symphony Multi-Repo Setup

This directory holds the local orchestration setup for running Symphony against
multiple repositories on this Mac.

Configured repos:

- `socratic` -> `socratic-app`
- `coth` -> `compliments-on-the-house`
- `coth-video` -> `compliments-on-the-house-video-automation`

Design choices:

- One Symphony process per repo.
- One concurrent agent per repo (`max_concurrent_agents: 1`) so the machine can
  work across all three repos at once without oversubscribing itself.
- Kiosk-safe default: no browser is launched and the Symphony web dashboard is
  disabled unless you explicitly enable it.
- `LINEAR_API_KEY` stays outside committed files.
- Linear project slugs are rendered from local env because Symphony does not
  natively resolve `tracker.project_slug` from env vars.
- Each repo workflow owns its own workspace bootstrap rules.
- The `coth` workflow seeds new workspaces from a dedicated local rolling stack
  source at `~/code/symphony-sources/compliments-on-the-house-stack`.
- That COTH stack is refreshed against the current GitHub `staging` branch
  before bootstrap, while preserving any local stack-only commits that were
  already promoted for downstream tickets.
- The `coth` workflow also overlays the canonical local repo docs
  (`AGENTS.md`, `ARCHITECTURE.md`, `WORKFLOW.md`, and `docs/`) into new
  workspaces so unattended runs inherit the current local planning/context
  instead of an older remote-only snapshot.

## First-Time Setup

1. Copy [symphony.env.example](./symphony.env.example)
   to `~/symphony/orchestration/symphony.env`.
2. Fill in:
   - `LINEAR_API_KEY`
   - `SYMPHONY_SOCRATIC_PROJECT_SLUG`
   - `SYMPHONY_COTH_PROJECT_SLUG`
   - `SYMPHONY_COTH_VIDEO_PROJECT_SLUG`
   - optionally `SYMPHONY_ENABLE_DASHBOARD=1` if you want the web overview
3. Start one repo or all repos:
   - `symphony-start socratic`
   - `symphony-start coth`
   - `symphony-start coth-video`
   - `symphony-start-all`

These commands are `launchd`-backed. They do not require keeping terminal tabs
open.

## Startup behavior

- The LaunchAgents are configured to auto-start on login/reboot.
- They run as background jobs and do not open Terminal or a browser window.
- With `SYMPHONY_ENABLE_DASHBOARD=0`, Symphony does not expose the overview
  panel at all.
- With `SYMPHONY_ENABLE_DASHBOARD=1`, Symphony serves the overview panel on the
  configured localhost ports, but still does not auto-open a browser.

## Kiosk-safe behavior

- This setup is intended to stay in the background and not interrupt the
  compbot kiosk session.
- `ProcessType=Background` is set in each LaunchAgent.
- `RunAtLoad=true` means the services will auto-start on the next login/reboot
  once the agents are loaded into the user domain.
- If the agents are currently unloaded, changing `RunAtLoad` does not start
  them immediately in the current session.
- The default env keeps `SYMPHONY_ENABLE_DASHBOARD=0`, so there is no overview
  panel to auto-open or refresh in the browser.
- The local `symphony-manage` wrapper passes Symphony's required preview
  acknowledgement flag automatically for unattended background runs.
- The local `symphony-manage` wrapper also prepends the bundled Codex app path
  (`/Applications/Codex.app/Contents/Resources`) so `launchd` can resolve the
  `codex` command without relying on an interactive shell profile.

## Commands

- `symphony-status`
- `symphony-start <socratic|coth|coth-video>`
- `symphony-stop <socratic|coth|coth-video>`
- `symphony-start-all`
- `symphony-stop-all`

## Dashboards

- `socratic`: `http://localhost:4311`
- `coth`: `http://localhost:4312`
- `coth-video`: `http://localhost:4313`

These URLs only exist when `SYMPHONY_ENABLE_DASHBOARD=1`.

## Paths

- Templates: [templates](./templates)
- Orchestration scripts: [scripts](./scripts)
- Generated workflows: `./generated`
- Logs: `./logs`
- PID files: `./run`
- LaunchAgents:
  - `~/Library/LaunchAgents/com.jarrad.symphony.socratic.plist`
  - `~/Library/LaunchAgents/com.jarrad.symphony.coth.plist`
  - `~/Library/LaunchAgents/com.jarrad.symphony.coth-video.plist`
