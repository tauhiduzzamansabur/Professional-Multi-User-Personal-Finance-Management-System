# Security Checklist

- Browser routes use Django sessions, CSRF middleware, and POST for mutations. API routes require authenticated JWT or session authentication.
- Access tokens are short-lived (10 minutes); refresh tokens rotate and are blacklisted after rotation.
- New accounts remain inactive until the signed email verification link is explicitly confirmed with POST. Django Axes locks repeated login failures; API and token views use configurable throttling.
- Querysets are filtered to a workspace membership. Viewer roles are read-only; owner/admin are required for invitations.
- Invitation acceptance requires an authenticated account whose email matches a non-expired, non-revoked invitation; GET is non-mutating and acceptance is POST-only.
- Workspace owner uniqueness is enforced by a conditional database constraint. Ownership transfer locks both membership rows.
- Amounts use decimal precision and financial writes are atomic. Transaction/account/category ownership is validated server-side.
- Ledger corrections are append-only reversal records requiring a reason; duplicate reversals are prevented by one-to-one database relations.
- Production mode enables HTTPS redirect, secure session/CSRF cookies, and HSTS. Caddy handles TLS certificates and HTTPS proxying.
- Keep secrets in environment variables/GitHub secrets. Never commit `.env`, database dumps, or credentials.
- Compressed PostgreSQL backup files are encrypted with GnuPG AES-256; keep the passphrase separately and store copies off-site.

Before production: configure a real email provider, login/API rate limits, CSP and security headers as appropriate, dependency scanning, encrypted backups and restore tests, observability, audit retention, and an independent penetration/security review. Financial postings should not be edited or deleted directly; corrections use the reviewed reversal flow.