#!/usr/bin/env python3
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from typing import Optional
from urllib import error, request

OVERLAY_ITEMS = [
    'package.json',
    'AGENTS.md',
    'ARCHITECTURE.md',
    'WORKFLOW.md',
    'scripts',
    'docs',
]


def default_local_source() -> Path:
    return Path(
        os.environ.get(
            'SYMPHONY_COTH_LOCAL_SOURCE',
            str(Path.home() / 'compliments-on-the-house'),
        )
    ).expanduser()


def default_stack_root() -> Path:
    return Path(
        os.environ.get(
            'SYMPHONY_COTH_STACK_ROOT',
            str(Path.home() / 'code' / 'symphony-sources' / 'compliments-on-the-house-stack'),
        )
    ).expanduser()


def default_meta_root() -> Path:
    return Path(
        os.environ.get(
            'SYMPHONY_COTH_STACK_META_ROOT',
            str(Path.home() / 'code' / 'symphony-sources' / 'compliments-on-the-house-stack-meta'),
        )
    ).expanduser()


def default_stack_branch() -> str:
    return os.environ.get('SYMPHONY_COTH_STACK_BRANCH', 'symphony/coth-stack')


def default_base_branch() -> str:
    return os.environ.get('SYMPHONY_COTH_BASE_BRANCH', 'staging')


def run(cmd, cwd=None, capture=True, check=True):
    result = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        text=True,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.STDOUT,
    )
    if check and result.returncode != 0:
        output = result.stdout.strip() if result.stdout else ''
        raise RuntimeError(f"command failed ({result.returncode}): {' '.join(cmd)}\n{output}")
    if capture:
        return (result.stdout or '').strip()
    return ''


def git(repo, *args, capture=True, check=True):
    return run(['git', *args], cwd=repo, capture=capture, check=check)


def remove_path(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def sync_overlay_item(source_root: Path, dest_root: Path, relative_path: str) -> None:
    source = source_root / relative_path
    dest = dest_root / relative_path

    if dest.exists() or dest.is_symlink():
        remove_path(dest)

    if not source.exists() and not source.is_symlink():
        return

    dest.parent.mkdir(parents=True, exist_ok=True)

    if source.is_dir() and not source.is_symlink():
        shutil.copytree(source, dest, symlinks=True)
    else:
        shutil.copy2(source, dest, follow_symlinks=False)


def repo_has_changes(repo: Path) -> bool:
    return bool(git(repo, 'status', '--porcelain'))


def current_sha(repo: Path) -> str:
    return git(repo, 'rev-parse', '--short=12', 'HEAD')


def current_full_sha(repo: Path) -> str:
    return git(repo, 'rev-parse', 'HEAD')


def try_origin_url(repo: Path):
    try:
        value = git(repo, 'remote', 'get-url', 'origin')
        return value or None
    except Exception:
        return None


def ensure_origin_remote(repo: Path, origin_url: Optional[str]) -> None:
    if not origin_url:
        return

    current = try_origin_url(repo)
    if current == origin_url:
        return

    if current:
        git(repo, 'remote', 'set-url', 'origin', origin_url, capture=False)
    else:
        git(repo, 'remote', 'add', 'origin', origin_url, capture=False)


def git_ref_exists(repo: Path, ref: str) -> bool:
    result = subprocess.run(
        ['git', 'rev-parse', '--verify', '--quiet', ref],
        cwd=str(repo),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    return result.returncode == 0


def sync_stack_branch(repo: Path, stack_branch: str, base_branch: str) -> None:
    if repo_has_changes(repo):
        raise RuntimeError(
            f'stack repo {repo} has uncommitted changes; resolve them before provisioning new workspaces'
        )

    git(repo, 'fetch', 'origin', '--prune', capture=False)

    base_ref = f'origin/{base_branch}'
    if not git_ref_exists(repo, base_ref):
        raise RuntimeError(f'missing base ref {base_ref} in stack repo {repo}')

    if git_ref_exists(repo, f'refs/heads/{stack_branch}'):
        git(repo, 'checkout', stack_branch, capture=False)
    else:
        git(repo, 'checkout', '-B', stack_branch, base_ref, capture=False)
        git(repo, 'branch', '--set-upstream-to', base_ref, stack_branch, capture=False)
        return

    git(repo, 'branch', '--set-upstream-to', base_ref, stack_branch, capture=False)

    ahead_behind = git(repo, 'rev-list', '--left-right', '--count', f'{stack_branch}...{base_ref}')
    ahead, behind = [int(value) for value in ahead_behind.split()]

    if ahead == 0:
        git(repo, 'reset', '--hard', base_ref, capture=False)
        return

    if behind == 0:
        return

    result = subprocess.run(
        ['git', 'rebase', base_ref],
        cwd=str(repo),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if result.returncode == 0:
        return

    subprocess.run(
        ['git', 'rebase', '--abort'],
        cwd=str(repo),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    output = (result.stdout or '').strip()
    raise RuntimeError(
        f'failed to replay {stack_branch} onto {base_ref}; resolve stack sync before provisioning\n{output}'
    )


def sanitize_branch_name(name: str) -> str:
    cleaned = re.sub(r'[^A-Za-z0-9._/-]+', '-', name).strip('-')
    cleaned = re.sub(r'/+', '/', cleaned)
    return cleaned or 'codex/coth-ticket'


def fallback_issue_branch(issue_identifier: str) -> str:
    slug = sanitize_branch_name(issue_identifier.lower())
    if '/' not in slug:
        slug = f'codex/{slug}'
    return slug


def fetch_issue(identifier: str):
    token = os.environ.get('LINEAR_API_KEY')
    if not token:
        return None

    endpoint = os.environ.get('LINEAR_ENDPOINT', 'https://api.linear.app/graphql')
    query = """
    query IssueByIdentifier($identifier: String!) {
      issues(filter: { identifier: { eq: $identifier } }) {
        nodes {
          id
          identifier
          title
          branchName
          state { name }
        }
      }
    }
    """
    payload = json.dumps({'query': query, 'variables': {'identifier': identifier}}).encode('utf-8')
    req = request.Request(
        endpoint,
        data=payload,
        headers={
            'Authorization': token,
            'Content-Type': 'application/json',
        },
        method='POST',
    )

    try:
        with request.urlopen(req, timeout=30) as response:
            data = json.loads(response.read().decode('utf-8'))
    except error.HTTPError as exc:
        body = exc.read().decode('utf-8', errors='replace')
        raise RuntimeError(f'Linear HTTP error {exc.code}: {body}') from exc
    except Exception as exc:
        raise RuntimeError(f'Failed to query Linear for {identifier}: {exc}') from exc

    if data.get('errors'):
        raise RuntimeError(f"Linear GraphQL error: {data['errors']}")

    nodes = (((data.get('data') or {}).get('issues') or {}).get('nodes') or [])
    if not nodes:
        return None

    node = nodes[0]
    state = ((node.get('state') or {}).get('name'))
    return {
        'id': node.get('id'),
        'identifier': node.get('identifier') or identifier,
        'title': node.get('title') or identifier,
        'branch_name': node.get('branchName'),
        'state': state,
    }


def bootstrap_record_path(meta_root: Path) -> Path:
    return meta_root / 'bootstrap.json'


def workspace_metadata_path(workspace: Path) -> Path:
    return workspace / '.git' / 'symphony-stack' / 'workspace.json'


def ledger_path(meta_root: Path) -> Path:
    return meta_root / 'ledger.jsonl'


def last_ledger_entry(meta_root: Path, issue_identifier: str):
    path = ledger_path(meta_root)
    if not path.exists():
        return None

    for raw_line in reversed(path.read_text().splitlines()):
        line = raw_line.strip()
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get('issue_identifier') == issue_identifier:
            return entry
    return None


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + '\n')


def append_jsonl(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(payload, sort_keys=True) + '\n')


def ensure_stack_repo(
    local_source: Path,
    stack_root: Path,
    meta_root: Path,
    stack_branch: str,
    base_branch: str,
) -> None:
    meta_root.mkdir(parents=True, exist_ok=True)
    created = not (stack_root / '.git').exists()
    origin_url = try_origin_url(local_source)

    if created:
        stack_root.parent.mkdir(parents=True, exist_ok=True)
        clone_source = origin_url or str(local_source)
        run(['git', 'clone', clone_source, str(stack_root)], capture=False)

    ensure_origin_remote(stack_root, origin_url)
    sync_stack_branch(stack_root, stack_branch, base_branch)

    bootstrap_path = bootstrap_record_path(meta_root)
    if created or not bootstrap_path.exists():
        for relative in OVERLAY_ITEMS:
            sync_overlay_item(local_source, stack_root, relative)

        git(stack_root, 'add', '-A', capture=False)
        if repo_has_changes(stack_root):
            git(
                stack_root,
                'commit',
                '-m',
                'chore(stack): bootstrap local coth context',
                capture=False,
            )

        write_json(
            bootstrap_path,
            {
                'bootstrapped_at': datetime.now(timezone.utc).isoformat(),
                'local_source': str(local_source),
                'local_source_sha': current_full_sha(local_source),
                'local_source_branch': git(local_source, 'rev-parse', '--abbrev-ref', 'HEAD'),
                'base_branch': base_branch,
                'stack_branch': stack_branch,
                'stack_origin': try_origin_url(stack_root),
                'stack_sha': current_full_sha(stack_root),
            },
        )


def bootstrap_workspace(
    local_source: Path,
    stack_root: Path,
    meta_root: Path,
    workspace: Path,
    issue_identifier: str,
    stack_branch: str,
    base_branch: str,
) -> None:
    ensure_stack_repo(local_source, stack_root, meta_root, stack_branch, base_branch)

    issue_data = None
    try:
        issue_data = fetch_issue(issue_identifier)
    except Exception as exc:
        print(f'warning: failed to fetch issue metadata for {issue_identifier}: {exc}', file=sys.stderr)

    issue_branch = sanitize_branch_name((issue_data or {}).get('branch_name') or fallback_issue_branch(issue_identifier))

    run(['git', 'clone', str(stack_root), '.'], cwd=workspace, capture=False)

    origin_url = try_origin_url(local_source)
    if origin_url:
        git(workspace, 'remote', 'set-url', 'origin', origin_url, capture=False)
        git(workspace, 'fetch', 'origin', '--prune', capture=False)

    if git_ref_exists(workspace, f'refs/heads/{stack_branch}'):
        git(workspace, 'branch', '--set-upstream-to', f'origin/{base_branch}', stack_branch, capture=False)
    git(workspace, 'checkout', stack_branch, capture=False)
    git(workspace, 'checkout', '-B', issue_branch, stack_branch, capture=False)

    write_json(
        workspace_metadata_path(workspace),
        {
            'bootstrapped_at': datetime.now(timezone.utc).isoformat(),
            'issue_identifier': issue_identifier,
            'issue_branch': issue_branch,
            'stack_base_branch': base_branch,
            'stack_branch': stack_branch,
            'stack_root': str(stack_root),
            'stack_base_sha': current_full_sha(stack_root),
            'origin_url': origin_url,
            'local_source': str(local_source),
            'local_source_sha': current_full_sha(local_source),
            'local_source_branch': git(local_source, 'rev-parse', '--abbrev-ref', 'HEAD'),
        },
    )

    print(json.dumps({'action': 'bootstrapped', 'issue_identifier': issue_identifier, 'issue_branch': issue_branch, 'stack_sha': current_sha(stack_root)}))


def wipe_worktree(repo: Path) -> None:
    for child in repo.iterdir():
        if child.name == '.git':
            continue
        remove_path(child)


def restore_snapshot_from_head(workspace: Path, stack_root: Path) -> str:
    with tempfile.NamedTemporaryFile(suffix='.tar', delete=False) as handle:
        archive_path = Path(handle.name)

    try:
        git(workspace, 'archive', '--format=tar', '-o', str(archive_path), 'HEAD', capture=False)
        with tarfile.open(archive_path) as archive:
            archive.extractall(stack_root)
        return 'head-archive'
    finally:
        if archive_path.exists():
            archive_path.unlink()


def restore_snapshot_from_worktree(workspace: Path, stack_root: Path) -> str:
    files = git(workspace, 'ls-files', '-co', '--exclude-standard').splitlines()
    for relative in files:
        if not relative:
            continue
        source = workspace / relative
        dest = stack_root / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        if source.is_symlink():
            target = os.readlink(source)
            if dest.exists() or dest.is_symlink():
                remove_path(dest)
            os.symlink(target, dest)
        else:
            shutil.copy2(source, dest)
    return 'working-tree'


def promote_if_human_review(
    local_source: Path,
    stack_root: Path,
    meta_root: Path,
    workspace: Path,
    issue_identifier: str,
    stack_branch: str,
    base_branch: str,
    issue_state: str = None,
    issue_title: str = None,
) -> None:
    ensure_stack_repo(local_source, stack_root, meta_root, stack_branch, base_branch)

    issue_data = None
    if issue_state is None or issue_title is None:
        try:
            issue_data = fetch_issue(issue_identifier)
        except Exception as exc:
            print(f'warning: failed to fetch issue metadata for {issue_identifier}: {exc}', file=sys.stderr)

    resolved_state = issue_state or ((issue_data or {}).get('state'))
    resolved_title = issue_title or ((issue_data or {}).get('title')) or issue_identifier

    if resolved_state != 'Human Review':
        print(json.dumps({'action': 'skipped', 'reason': 'not-human-review', 'issue_identifier': issue_identifier, 'state': resolved_state}))
        return

    metadata_path = workspace_metadata_path(workspace)
    metadata = json.loads(metadata_path.read_text()) if metadata_path.exists() else {}
    workspace_head = current_full_sha(workspace)
    dirty = repo_has_changes(workspace)

    previous_entry = last_ledger_entry(meta_root, issue_identifier)
    if previous_entry and previous_entry.get('workspace_head') == workspace_head and previous_entry.get('workspace_dirty') == dirty:
        print(json.dumps({'action': 'skipped', 'reason': 'already-promoted', 'issue_identifier': issue_identifier, 'workspace_head': workspace_head}))
        return

    git(stack_root, 'checkout', stack_branch, capture=False)
    parent_stack_sha = current_full_sha(stack_root)
    wipe_worktree(stack_root)

    if dirty:
        snapshot_mode = restore_snapshot_from_worktree(workspace, stack_root)
    else:
        snapshot_mode = restore_snapshot_from_head(workspace, stack_root)

    git(stack_root, 'add', '-A', capture=False)

    changed = repo_has_changes(stack_root)
    if changed:
        commit_title = re.sub(r'\s+', ' ', resolved_title).strip()
        git(
            stack_root,
            'commit',
            '-m',
            f'stack(coth): promote {issue_identifier} - {commit_title}',
            capture=False,
        )

    stack_head = current_full_sha(stack_root)
    patch_path = None
    if changed:
        patches_dir = meta_root / 'patches'
        patches_dir.mkdir(parents=True, exist_ok=True)
        patch_path = patches_dir / f'{issue_identifier}-{stack_head[:12]}.patch'
        patch_path.write_text(git(stack_root, 'format-patch', '-1', '--stdout', stack_head) + '\n')

    entry = {
        'action': 'promoted' if changed else 'noop',
        'issue_branch': metadata.get('issue_branch'),
        'issue_identifier': issue_identifier,
        'issue_state': resolved_state,
        'issue_title': resolved_title,
        'patch_path': str(patch_path) if patch_path else None,
        'promoted_at': datetime.now(timezone.utc).isoformat(),
        'snapshot_mode': snapshot_mode,
        'stack_branch': stack_branch,
        'stack_head': stack_head,
        'stack_parent': parent_stack_sha,
        'workspace': str(workspace),
        'workspace_dirty': dirty,
        'workspace_head': workspace_head,
    }
    append_jsonl(ledger_path(meta_root), entry)
    print(json.dumps(entry))


def main() -> int:
    parser = argparse.ArgumentParser(description='Manage the rolling COTH Symphony stack.')
    parser.add_argument('--local-source', default=str(default_local_source()))
    parser.add_argument('--stack-root', default=str(default_stack_root()))
    parser.add_argument('--meta-root', default=str(default_meta_root()))
    parser.add_argument('--stack-branch', default=default_stack_branch())
    parser.add_argument('--base-branch', default=default_base_branch())

    subparsers = parser.add_subparsers(dest='command', required=True)

    bootstrap_parser = subparsers.add_parser('bootstrap-workspace')
    bootstrap_parser.add_argument('--workspace', default='.')
    bootstrap_parser.add_argument('--issue-identifier')

    promote_parser = subparsers.add_parser('promote-if-human-review')
    promote_parser.add_argument('--workspace', default='.')
    promote_parser.add_argument('--issue-identifier')
    promote_parser.add_argument('--issue-state')
    promote_parser.add_argument('--issue-title')

    args = parser.parse_args()
    local_source = Path(args.local_source).expanduser().resolve()
    stack_root = Path(args.stack_root).expanduser().resolve()
    meta_root = Path(args.meta_root).expanduser().resolve()
    stack_branch = args.stack_branch
    base_branch = args.base_branch

    workspace = Path(getattr(args, 'workspace', '.')).expanduser().resolve()
    issue_identifier = getattr(args, 'issue_identifier', None) or workspace.name

    try:
        if args.command == 'bootstrap-workspace':
            bootstrap_workspace(
                local_source,
                stack_root,
                meta_root,
                workspace,
                issue_identifier,
                stack_branch,
                base_branch,
            )
        elif args.command == 'promote-if-human-review':
            promote_if_human_review(
                local_source,
                stack_root,
                meta_root,
                workspace,
                issue_identifier,
                stack_branch,
                base_branch,
                issue_state=args.issue_state,
                issue_title=args.issue_title,
            )
        else:
            raise RuntimeError(f'unknown command: {args.command}')
    except Exception as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 1

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
