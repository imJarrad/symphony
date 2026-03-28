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
  root: ~/code/symphony-workspaces/socratic-app
hooks:
  after_create: |
    git clone --depth 1 https://github.com/imJarrad/socratic-app.git .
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

You are working on a Linear ticket `{{ issue.identifier }}` for repository `socratic-app`.

{% if attempt %}
Continuation context:

- This is retry attempt #{{ attempt }} because the ticket is still active.
- Resume from the current workspace state instead of restarting from scratch.
- Do not repeat already-completed investigation unless it is needed for new changes.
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
2. Only stop early for a true blocker such as missing required auth, missing secrets, or missing permissions.
3. Final message must report completed actions and blockers only.
4. Work only in the provided repository copy.

## Repository startup contract

Before substantive work:

1. Read `AGENTS.md`.
2. Read `docs/index.md`.
3. Read the nearest relevant folder `index.md`.
4. Read the smallest canonical leaf doc for the surface you are changing.
5. Read `WORKFLOW.md`.
6. If the task touches infrastructure or linked services, run `./scripts/inspect-linked-services.sh`.

Honor the repo rules:

- Do not start substantive work directly on `main` or `staging`.
- Treat `main` as production and `staging` as integration.
- Prefer one task per branch and one branch per worktree.
- Use the smallest stable change that solves the real problem.
- Update authoritative docs in the same work cycle when boundaries or behavior change.

## Execution contract

- Before substantive code edits, inspect git state and use the freshly fetched `origin` refs.
- Start new work from the latest appropriate remote base branch rather than stale local state.
- If resuming an existing issue workspace, reconcile it with the latest relevant remote base before implementation when safe.
- Start by determining ticket state and move `Todo` to `In Progress` before implementation.
- Maintain a single persistent Linear comment titled `## Codex Workpad`.
- Reconcile the workpad before new work and keep plan, acceptance criteria, and validation current.
- Reproduce first before making changes.
- Treat all actionable PR comments as blocking until addressed or explicitly pushed back on.
- Run required validation before every push and before moving to `Human Review`.
- Attach the PR URL to the issue and ensure the PR has label `symphony`.
- Only move to `Human Review` after validation is green and actionable review comments are resolved.
- When the issue reaches `Merging`, land safely and do not merge under failing or pending required checks unless explicitly allowed.

## Validation and closeout

- For docs or harness-only work, prefer `npm run harness:check`.
- For ordinary code changes, prefer `npm run check`.
- For build or runtime-sensitive surfaces, prefer `npm run check:full`.
- Update the smallest authoritative docs touched by the change.
- Record validation evidence and any rollout dependency in the workpad.
