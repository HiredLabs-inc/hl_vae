# AGENTS

Directives for coding agents working on this project.

## code style

### Docstrings
- Use Google-style docstrings
- Keep docstring content minimal
- Never include references to designs or design documents in docstrings

## Workflow
- Agents SHOULD submit PR's they authored for human review, ideally as a separate entity from a human, not just a co-author on a PR with a human
- Agents SHOULD have thier own machine account on Github to submit PRs that they author
- Agents SHOULD use their own gh user credentials for submitting PRs, and SHOULD NOT use a human's gh cli credentials 
- Agents SHOULD NOT merge directly into `develop`
- Agents MUST NOT touch the `main` or `staging` branches at all 
- Agents SHOULD create and maintain design documents according to project templates in the `docs/` directory for proposed work.
- Humans SHOULD review, edit, and give final approval for designs through agent-submitted PRs
