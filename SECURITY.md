# Security policy

## Scope

This repository is a local-development source distribution, not a hosted service or an account backup. Do not expose the development servers to the public internet as-is. The production security model and any deployed environment require their own review.

## Report a security issue

Please use GitHub's private vulnerability reporting feature if it is enabled on this repository. If it is unavailable, request a private reporting channel without posting exploit details, credentials, database records, session tokens or real account information. Do not attach live `.env` files, logs containing credentials, database dumps or user saves to a public issue.

A useful private report includes the affected commit, a description of the behavior, minimum sanitized reproduction steps and impact. Use synthetic accounts and a disposable database when testing. Please avoid accessing accounts, systems or data you do not own or have permission to test.

## Local and hosted configuration

- Keep `.env`, keys, passwords, databases, account backup files and test artifacts out of Git. Replace example configuration with locally generated credentials.
- The supplied developer stack is intended for loopback use. `APP_ENV=production` fails closed unless secure cookies, explicit canonical HTTPS origins and an explicit PostgreSQL connection are configured. The application rejects non-HTTPS/incorrect Host requests in production and disables API documentation there. A real deployment must terminate TLS at a trusted reverse proxy, overwrite forwarding headers, preserve the canonical public Host, restrict Uvicorn proxy trust to the specific proxy address, and prevent direct access to the application port. Configure least-privilege database roles and encrypted backups separately; this repository does not supply or certify an Internet deployment.
- Runtime protections are layered: password hashing, opaque session tokens stored as digests, owner-scoped access, input validation, edition-specific validation and same-origin rules. The API also bounds request bodies at 1 MiB and uses bounded in-process throttling. A hosted reverse proxy must enforce its own request/time/concurrency limits, and a multi-worker deployment needs independently designed shared rate limits. These measures reduce risk but do not guarantee absolute security.
- Browser-local visit opt-out and guest language preferences are not account or cross-device secrets; an inferred language is not saved automatically. Keep real session data separate from tests.

Supported releases and patch policy are not implied merely by publishing source. Review the current repository and deployment rather than assuming old test results certify a particular hosted system.
