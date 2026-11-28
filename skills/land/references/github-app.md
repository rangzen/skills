# GitHub App client

The `land` steps that talk to GitHub, written for the `github-access-by-app` skill's helper instead of `gh`.
Load that skill first: it owns the setup and the credential rules.

Every call below runs from that skill's directory:

```bash
python3 scripts/github_app_api.py api <METHOD> <PATH> [--data '<json>']
```

`{owner}/{repo}` comes from the `origin` URL, `<branch>` is the feature branch, `<default>` the default branch.

## Calls

| `land` step | API call |
| --- | --- |
| Find the branch's PR | `GET /repos/{owner}/{repo}/pulls?head={owner}:<branch>&state=all` |
| Default-branch protection | `GET /repos/{owner}/{repo}/branches/<default>/protection` |
| Allowed merge methods | `GET /repos/{owner}/{repo}` (`allow_squash_merge`, `allow_merge_commit`, `allow_rebase_merge`) |
| Create the PR | `POST /repos/{owner}/{repo}/pulls` with `{"title", "head": "<branch>", "base": "<default>", "body"}` |
| PR merge readiness and state | `GET /repos/{owner}/{repo}/pulls/<n>` (`mergeable`, `mergeable_state`, `head.sha`) |
| Checks on the PR head | `GET /repos/{owner}/{repo}/commits/<sha>/check-runs` and `GET /repos/{owner}/{repo}/commits/<sha>/status` |
| Merge | `PUT /repos/{owner}/{repo}/pulls/<n>/merge` with `{"merge_method": "squash" \| "merge" \| "rebase"}` |
| Confirm merged (clean step) | `GET /repos/{owner}/{repo}/pulls/<n>` (`merged` is `true` and `base.ref` is `<default>`) |
| Delete the remote branch | `git push origin --delete <branch>` (git, not the API) |

Write the PR body to a file and build the JSON with a short script, so quotes and newlines in the body survive.

## Reading the answers

- **Checks**: the combined status reports `state` `pending` when the commit has no statuses at all, so read `total_count` first: `0` means there are no statuses to wait for.
  Otherwise wait while any check run has `status` other than `completed` or the combined `state` is `pending`, re-reading every 30 seconds or so.
  Green means every completed run has `conclusion` `success`, `neutral`, or `skipped`, and the combined state is `success` or `total_count` is `0`.
  No check runs and no statuses means the repo has no CI: treat it as green.
- **Merge readiness**: `mergeable_state` `clean` means mergeable now.
  `blocked` means a required review or check is missing, `dirty` means a conflict, `unknown` means GitHub is still computing it: re-read after a few seconds.
- **Protection**: a `404` means the branch is not protected.
  A `403` means the app cannot read protection settings: treat protection as unknown and decide the path from the other signals.
- **Merge**: a `405` means GitHub refused the merge (reviews, checks, or method not allowed); report its message and stop.
  A `403` means the app lacks the `contents` or `pull_requests` write permission; report it and stop.

PRs created this way show the app's bot account as their author.
