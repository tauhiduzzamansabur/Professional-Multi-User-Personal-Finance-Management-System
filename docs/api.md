# API Contract

All routes below require JWT bearer authentication unless otherwise noted. Obtain tokens with `POST /api/auth/token/` using `username` and `password`; refresh with `POST /api/auth/token/refresh/`. Refresh rotation is enabled; revoke refresh tokens with `POST /api/auth/token/blacklist/`.

Unverified accounts cannot authenticate. API and JWT throttles are configurable through `API_ANON_RATE`, `API_USER_RATE`, `JWT_TOKEN_RATE`, and `JWT_REFRESH_RATE`.

| Method | Route | Description |
|---|---|---|
| GET, POST | `/api/accounts/?workspace=<id>` | List/create accounts in a member workspace |
| GET | `/api/accounts/{id}/?workspace=<id>` | Read one authorized account |
| GET, POST | `/api/transactions/?workspace=<id>` | List/create transactions in a member workspace |
| GET | `/api/transactions/{id}/?workspace=<id>` | Read one authorized transaction |
| POST | `/api/transactions/{id}/reverse/?workspace=<id>` | Reverse a transaction; JSON body requires `reason` |
| GET, POST | `/api/transfers/?workspace=<id>` | List/create account transfers |
| POST | `/api/transfers/{id}/reverse/?workspace=<id>` | Reverse both sides of a transfer; JSON body requires `reason` |
| GET | `/api/reports/summary/?year=2026&workspace=<id>` | Monthly aggregate totals |
| GET | `/health/` | Database-backed health check |

Authenticated browser report: `GET /reports/transactions.pdf` downloads a PDF using the same filters as the transaction list.

The workspace query parameter is not an authority grant: membership is checked for every request and relation serializer fields are scoped before validation. Omit it to use the user's first workspace membership. Transaction/account/transfer updates and deletes are disabled to preserve ledger integrity. Transaction and transfer reversals append correction records and require a reason. Family UI routes provide multiple workspace selection, role management, ownership transfer, removal, expiring/revocable emailed invitations, and email-bound invitation acceptance.