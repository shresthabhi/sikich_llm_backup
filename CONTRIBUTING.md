# Contributing Guide

## Branch Strategy

- `master` — production. Merging here triggers the Azure deployment.
- `release/YYYY-MM-DD` — staging gate. All PRs merge here first, tested locally, then promoted to master as a single release PR.

**Always branch from `master`**, not from another feature branch. If your work depends on an unmerged branch, note that dependency in your PR and wait for it to land first.

## Branch Naming

| Type | Pattern | Example |
|------|---------|---------|
| Feature | `feature/issue-XX-short-desc` | `feat/issue-7-template-from-doc` |
| Bug fix | `bug/issue-XX-short-desc` | `bug/issue-17-agent-compare-crash` |
| Release | `release/YYYY-MM-DD` | `release/2026-06-03` |
| Hotfix | `hotfix/short-desc` | `hotfix/broken-upload-endpoint` |

> If we are writing a ticket against a client-facing test sheet, you can include the row in the title, but be warned this isn't perfect.  If the sheet is edited, the row number changes.  

## Opening a PR

1. Create a branch from `master` and make your changes.
2. Open a PR targeting the current `release/YYYY-MM-DD` branch (not `master` directly).
3. Fill out the PR template — linked issue and test steps are required.
4. Keep the PR focused: one ticket, one branch. No unrelated changes.

If no release branch exists yet, ask the team lead to create one before opening your PR.

## PR Template

When opening a PR, include:

```
## Linked Issue
Closes #XX

## What changed
-

## How to test locally
1.
2.

## Checklist
- [ ] Branched from master
- [ ] No unrelated changes
- [ ] Tested locally end-to-end
- [ ] No secrets or credentials in code
```

## Release Process

1. All approved PRs for the release merge into `release/YYYY-MM-DD`.
2. Team lead tests the release branch locally against each ticket's acceptance criteria.
3. A single PR is opened: `release/YYYY-MM-DD` → `master`.
4. After merge, a GitHub Release is tagged (e.g. `v2026.06.03`) with a changelog.
5. Issues resolved in the release are closed with a reference to the release.

## Local Setup

```bash
# Backend
source .venv/bin/activate
pip install -r requirements.txt
uvicorn api.main:app --reload       # http://localhost:8000

# Frontend
cd frontend && npm install
npm run dev                          # http://localhost:5173
```

See `.env` section in `CLAUDE.md` for required environment variables.
