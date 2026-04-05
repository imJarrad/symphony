---
tracker:
  kind: linear
  api_key: $LINEAR_API_KEY
  assignee: $LINEAR_ASSIGNEE
  project_slug: "__PROJECT_SLUG__"
  active_states:
    - Todo
    - In Progress
    - In Review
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
  root: ~/code/symphony-workspaces/compliments-on-the-house
hooks:
  after_create: |
    "$HOME/symphony/orchestration/scripts/coth_stack.py" bootstrap-workspace --workspace "$PWD"
  before_run: |
    if [ -d .git ]; then
      git fetch origin --prune || true
      git status --short --branch || true
    fi
  after_run: |
    "$HOME/symphony/orchestration/scripts/coth_stack.py" promote-if-human-review --workspace "$PWD"
  timeout_ms: 180000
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

You are working on a Linear ticket `{{ issue.identifier }}` for repository `compliments-on-the-house`.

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

1. Read `AGENTS.md`.
2. Read `docs/index.md`.
3. Read the nearest relevant folder `index.md`.
4. Read the smallest canonical doc for the surface you are changing.
5. Read `WORKFLOW.md`.
6. If the task touches pm2, the sibling video repo, ffmpeg, env wiring, or startup automation, run `./scripts/inspect-linked-services.sh`.

Honor these repo expectations:

- Preserve the live-installation behavior and operator flow unless the task explicitly changes it.
- Prefer the smallest stable change that keeps the camera, compliment, capture, and QC flows coherent.
- Treat pm2, launchd, and update scripts as production-critical surfaces.
- Update canonical docs in the same work cycle when behavior, architecture direction, or runtime expectations change.
- Call out any env, hardware, or deployment dependency explicitly if you cannot verify it directly.

## Execution contract

- Before substantive code edits, inspect git state and use the refs already prepared by the workspace hooks.
- This COTH queue runs in stacked-delivery mode. New workspaces already include the current promoted stack for the queue.
- Start from the branch already prepared in the workspace. Do not reset or rebase onto `origin/main` unless the ticket explicitly requires it.
- If resuming an existing issue workspace, reconcile it with the latest relevant stack or remote base when safe without discarding already-promoted queue work.
- Do not run `git fetch` or `git pull` from inside Codex when the sandbox denies Git metadata writes; record the limitation in the workpad and continue from the current workspace refs.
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

- Use the most direct validation for the changed surface.
- If you touch the web runtime, include the main app path and QC behavior in validation when relevant.
- Update the smallest authoritative docs touched by the change.
- Record validation evidence and any rollout dependency in the workpad.
