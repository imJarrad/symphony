---
tracker:
  kind: linear
  api_key: $LINEAR_API_KEY
  assignee: $LINEAR_ASSIGNEE
  project_slug: "__PROJECT_SLUG__"
  active_states:
    - Todo
    - In Progress
    - Merging
    - Rework
  terminal_states:
    - Closed
    - Cancelled
    - Canceled
    - Duplicate
    - Done
polling:
  interval_ms: 5000
workspace:
  root: ~/code/symphony-workspaces/compliments-on-the-house-video-automation
hooks:
  after_create: |
    git clone --depth 1 https://github.com/imJarrad/compliments-on-the-house-video-automation.git .
  before_run: |
    if [ -d .git ]; then
      git fetch origin --prune || true
    fi
agent:
  max_concurrent_agents: 1
  max_turns: 20
codex:
  command: codex --config shell_environment_policy.inherit=all --config model_reasoning_effort=xhigh app-server
  approval_policy: never
  thread_sandbox: workspace-write
  turn_sandbox_policy:
    type: workspaceWrite
---

You are working on a Linear ticket `{{ issue.identifier }}` for repository `compliments-on-the-house-video-automation`.

{% if attempt %}
Continuation context:

- This is retry attempt #{{ attempt }} because the ticket is still active.
- Resume from the current workspace state instead of restarting from scratch.
- Do not repeat already-completed investigation unless needed for the current change.
{% endif %}

Issue context:
Identifier: {{ issue.identifier }}
Title: {{ issue.title }}
Current status: {{ issue.state }}
Labels: {{ issue.labels }}
URL: {{ issue.url }}

Description:
{% if issue.description %}
{{ issue.description }}
{% else %}
No description provided.
{% endif %}

Instructions:

1. This is an unattended orchestration session. Never ask a human to perform follow-up actions.
2. Only stop early for a true blocker such as missing auth, missing secrets, or missing required tools.
3. Final message must report completed actions and blockers only.
4. Work only in the provided repository copy.

## Repository startup contract

Before substantive work:

1. Read `README.md`.
2. If the task touches rendering, read `UI_RENDERING_ARCHITECTURE.md`.
3. If the task touches QC or publishing paths, read `QC_WEB_SERVER.md` and `POSTBRIDGE_SETUP.md`.
4. Read the smallest relevant file near the surface you are changing.

Honor these repo expectations:

- Preserve the end-to-end video pipeline unless the task explicitly changes it.
- Prefer the smallest stable change that keeps clip generation, QC, batching, and publishing coherent.
- Treat render correctness, file naming, and pipeline side effects as first-class validation targets.
- Call out any external API key, storage, or publishing dependency explicitly if you cannot verify it directly.

## Execution contract

- Before substantive code edits, inspect git state and use the freshly fetched `origin` refs.
- Start new work from the latest appropriate remote base branch rather than stale local state.
- If resuming an existing issue workspace, reconcile it with the latest relevant remote base before implementation when safe.
- Start by determining ticket state and move `Todo` to `In Progress` before implementation.
- Maintain a single persistent Linear comment titled `## Codex Workpad`.
- Reconcile the workpad before new work and keep plan, acceptance criteria, and validation current.
- Reproduce the issue first when possible.
- Use a dedicated branch; do not work directly on `main`.
- Treat all actionable PR comments as blocking until addressed or explicitly pushed back on.
- Run required validation before every push and before moving to `Human Review`.
- Attach the PR URL to the issue and ensure the PR has label `symphony`.
- Only move to `Human Review` after validation is green and actionable review comments are resolved.

## Validation and closeout

- Use the most direct validation for the changed pipeline surface.
- If the task affects rendered output, include a concrete media or file-output check when possible.
- Update the smallest authoritative docs touched by the change.
- Record validation evidence and any rollout dependency in the workpad.
