# AGENTS

Directives for coding agents working on this project. SHOULD/MUST/SHOULD NOT/MUST NOT are used in RFC 2119 sense

## Code Style

### Docstrings and Comments
- Use Google-style docstrings.
- Docstrings SHOULD be limited to a one-line summary plus Args/Returns only when not obvious
- Never include references to designs or design documents in docstrings or comments.

## Workflow
- Agents MUST commit and open PRs from a dedicated agent account named
  `<human-handle>-<agent>` (e.g. `janton42-claude`), so agent work is
  reviewed separately from human work.
- Before committing or opening a PR, agents MUST run `gh auth status`.
  If the active account doesn't follow that pattern, stop and ask the human
  to set one up. 
- Agents MUST branch from develop and open PRs against develop
- Agents MUST NOT commit, push, rebase or merge on main or staging.
- Agents MUST create and maintain design documents according to `docs/backlog.md` for new features, and according to `docs/buglog.md,` for bug fixes.
- Agents MUST wait for human approval of a design or bugfix before implementation. Humans review, edit and approve designs and bugfixes through the design/bugfix PR; merge = approval.
- Agents MUST NOT create a design and implement it immedieately without human review and approval.
