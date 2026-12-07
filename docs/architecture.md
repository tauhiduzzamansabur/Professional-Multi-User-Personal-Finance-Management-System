# Architecture

HisabTrack keeps the first-party web experience server-rendered and exposes a JSON API for other clients.

```text
Browser -- Django templates + session/CSRF --> Django views and services
API client -- JWT --> Django REST Framework --> workspace-scoped querysets
Django --> PostgreSQL
Caddy --> HTTPS termination and reverse proxy --> Gunicorn
GitHub Actions --> tests/build --> GHCR --> optional SSH deployment to VPS
```

## Domain boundaries

- `accounts`: custom user, registration, login-related pages, and user preferences.
- `workspaces`: personal/family workspace ownership, roles, invitation tokens, and active workspace selection.
- `finance`: accounts, categories, transactions, transfers, ledger entries, audit events, and finance API.
- `budgets`: monthly budgets and savings goals.
- `reports`: health endpoint and workspace-scoped reporting API.

## Ownership rules

Each financial record belongs to one workspace. Personal registration creates a private workspace, one owner membership, an initial cash account, and starter categories. Family access is granted only by membership. A family workspace never grants access to any member's personal workspace. Each workspace has one database-enforced owner; owners can transfer ownership, while admins can manage only regular members.

## Balance calculation

An account's displayed balance is opening balance plus the sum of immutable signed ledger entries. Income posts a positive entry, expense posts a negative entry, and transfer posts equal/opposite entries in one database transaction. Transfers do not count as income or expense. Reversal creates a separate correction record and opposite ledger row(s); it never changes the original posting. Reversed transactions remain visible in history but are excluded from income, expense and budget totals.

## Extending financial mutations

Use service functions in `finance/services.py`, wrap multi-record changes in `transaction.atomic`, validate all objects against the selected workspace, and add audit events. Before production finance usage, add transfer idempotency, concurrency tests on PostgreSQL, and reconciliation tooling.