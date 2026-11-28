---
name: land
description: 'Land the current work: commit what belongs to it, push to the right branch, merge (directly or through a PR), then clean the local branch, remote branch, and worktree. Use when the user says "land", "land it", "ship it and clean up", or "commit, push, merge and clean".'
---

# land

Take the current work from "done in my checkout" to **landed**: merged into the default branch on the remote, with no leftover branch or worktree.
Same idea as `arc land` or `gh pr merge --delete-branch`, but it decides each step from the repo's state instead of assuming one workflow.

The work is **landed** when all of these hold:

- every change that belongs to the current work is on the remote default branch;
- the feature branch is gone locally and on the remote;
- the worktree used for the work is removed (when one was used);
- the local default branch matches the remote one.

When a step cannot finish (review pending, CI red, conflict), stop there, report what is left, and keep every branch and worktree in place.

## 1. Survey

Collect the state before touching anything:

```bash
git status --short --branch
git rev-parse --abbrev-ref HEAD
git remote show origin | sed -n 's/.*HEAD branch: //p'   # default branch
git rev-parse --git-dir --git-common-dir                 # differ inside a linked worktree
git worktree list
git log --oneline @{upstream}..HEAD 2>/dev/null          # unpushed commits
gh auth status                                           # picks the GitHub client
```

Pick the **GitHub client** for every GitHub call in the later steps:

- **gh** when `gh auth status` succeeds: use the `gh` commands as written below.
- **GitHub App** otherwise, or when the user prefers it: use the `github-access-by-app` skill, with the calls mapped in [`references/github-app.md`](references/github-app.md).

Then look up the branch's PR with that client (`gh pr view --json number,state,baseRefName,mergeable,reviewDecision,statusCheckRollup`).

Then name the **current work** in one sentence: what this branch, worktree, or session was for.
Use the conversation, the branch name, and the commits since the merge-base with the default branch.

## 2. Commit what belongs to the work

Sort every dirty or untracked file into **related** (part of the current work) or **unrelated**.
Commit the related files, following the `scoped-commits` convention and any commit rules in the project's `AGENTS.md` / `CLAUDE.md`.
Split into several commits when the related changes cover separate concerns.

Leave unrelated files untouched and list them in the final report.
Ask the user when a file's ownership is unclear, and when a file looks like a secret (`.env`, keys, tokens).

Done when `git status` shows only unrelated files.

## 3. Pick the landing path

Choose **PR** when any of these is true, otherwise choose **direct**:

- an open PR already exists for the branch (its base must be the default branch: when it targets another branch, stop and ask the user, since merging it would not land the work);
- the default branch is protected (the protection lookup, `gh api repos/{owner}/{repo}/branches/<default>/protection`, succeeds);
- the repo has CI that runs on pull requests (`.github/workflows/` with a `pull_request` trigger);
- the history shows the project merges through PRs (`git log --merges --oneline -20 <default>` mentions pull requests);
- the user asked for a PR.

If the work sits directly on the default branch:

- **direct** path: push the default branch, then go straight to step 8: there is no feature branch or merge, and step 7 has nothing to clean.
- **PR** path: move the commits to a feature branch named after the work (`git switch -c <branch>`, then `git branch -f <default> origin/<default>`), and continue on it.

## 4. Push

Push the feature branch to its upstream, setting one with `git push -u origin <branch>` when missing.
If the push is rejected because the remote moved, rebase onto the remote branch and push again.
Use `--force-with-lease` only on a feature branch that you rebased, never on the default branch.

## 5. Merge

### PR path

The commands below are the `gh` client's; with the GitHub App client, use the matching calls from [`references/github-app.md`](references/github-app.md).

1. Create the PR when none exists, using the `pr` skill for the body when it is available.
2. Wait for the checks with `gh pr checks --watch`.
3. Merge when the PR is mergeable, checks are green, and required reviews are approved:
   `gh pr merge --squash|--merge|--rebase` with the method the repo uses (check `gh repo view --json squashMergeAllowed,mergeCommitAllowed,rebaseMergeAllowed` and recent history).
   Leave the branches in place here: step 7 deletes them once the merge is confirmed.
4. When a review is still required, or checks fail, stop and report the PR URL with what blocks it.
   Merge only through the repo's normal rules: an admin bypass is the user's call, never yours.

### Direct path

1. `git fetch origin`, then rebase the feature branch onto `origin/<default>`.
2. Fast-forward the default branch to the feature branch and push it: `git push origin <branch>:<default>`.
3. If the push is rejected, fetch, rebase again, and retry.

## 6. Sync the default branch

Update the local default branch to `origin/<default>` in the main worktree (fast-forward only).
If the main worktree has local changes on that branch, leave them as they are and report it.

## 7. Clean

Clean only a feature branch: when `<branch>` is the default branch, skip this step.

Confirm the work reached the default branch before deleting anything, with either:

- the PR state is `MERGED` and its base is `<default>`;
- `git branch -r --contains <branch-tip>` lists `origin/<default>`.

A squash or rebase merge leaves the branch tip outside the default branch, so rely on the PR check in that case.

Then, in this order:

1. **Worktree**: when the work lived in a linked worktree, move to the main worktree and run `git worktree remove <path>`.
   If the harness created the worktree for the session (for example Claude Code's `ExitWorktree`), use the harness's own tool so it stays in sync.
   A worktree that still holds unrelated changes stays; ask the user what to do with them.
2. **Local branch**: `git branch -d <branch>`.
   Use `-D` only after confirming a squash or rebase merge through the PR state.
3. **Remote branch**: `git push origin --delete <branch>` when it still exists (the repo may delete merged branches automatically).
4. **Prune**: `git fetch --prune` and `git worktree prune`.

## 8. Report

Give a short summary:

- the commits created;
- the landing path and the PR URL when there is one;
- the merge commit or new default-branch `HEAD`;
- what was deleted (worktree, local branch, remote branch);
- anything left behind: unrelated files, a blocked PR, a kept worktree.
