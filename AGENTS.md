# AGENTS

Directives for coding agents working on this project.

## code style

### Docstrings and comments
- Use Google-style docstrings.
- Docstrings SHOULD be limited to a one-line summary plus Args/Returns only when not obvious
- Never include references to designs or design documents in docstrings or comments.

## Workflow
- Agents MUST open PRs as <machine-account>, so agent work is reviewed separately from human work.
- Agents MUST run `gh auth status` first. If it shows a human's account, stop and ask. 
- Agents MUST NOT merge any PRs.
- Agents MUST branch from develop, open PRs against develop, and never commit, push, rebase or merge on main or staging.
- Agents SHOULD create and maintain design documents according to `docs/backlog.md` for new features, and according to `templates/bugfix-template.md` for bug fixes.
- Agents MUST wait for human approval of a design before implementation.
- Agents MUST NOT create a design and implement it immedieately without human review and approval.
- Humans MUST review, edit, and give final approval for designs through agent-submitted PRs.

SHOULD/MUST/SHOULD NOT/MUST NOT are used in RFC 2119 sense
