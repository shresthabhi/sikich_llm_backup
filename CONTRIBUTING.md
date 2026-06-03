# Contributing Guide

## Branch Strategy

- `master` — production. Merging here triggers the Azure deployment.
- `release/YYYY-MM-DD` — staging gate. Created by the team lead when a deploy is being planned. Approved PRs are retargeted here, tested locally, then promoted to master as a single release PR.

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
2. Open a PR targeting `master`.
3. Fill out the PR template — linked issue and test steps are required.
4. Keep the PR focused: one ticket, one branch. No unrelated changes.

NOTE:  For your ticket and/or PR, please consider using screenshots and small video recordings showing the code and what it now does.

> When the team lead cuts a release, your PR will be retargeted from `master` to the `release/YYYY-MM-DD` branch. You don't need to do anything — just be aware your PR base may change before it is merged.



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

1. Team lead decides what's going into the release and creates a `release/YYYY-MM-DD` branch from `master`.
2. Approved PRs are retargeted from `master` to the release branch and merged.
3. Team lead tests the release branch locally against each ticket's acceptance criteria.
4. A single PR is opened: `release/YYYY-MM-DD` → `master`.
5. After merge, a GitHub Release is tagged (e.g. `v2026.06.03`) with a changelog.
6. Issues resolved in the release are closed with a reference to the release.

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
