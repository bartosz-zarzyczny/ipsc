# Security Policy

## Supported versions

The project has no numbered releases. Security fixes are made only on the current `main` branch.

| Version | Supported |
|---|---|
| current `main` | yes |
| any older commit or image built from it | no — update and rebuild |

## Reporting a vulnerability

Please **do not** open a public issue for a security problem.

Use GitHub private vulnerability reporting: open the **Security** tab of this repository and choose **Report a vulnerability**. You can write in English or Polish.

Please include:

- the affected commit,
- how you run the application (Docker or local, behind a proxy or not),
- steps to reproduce and the impact you expect.

Do not attach real match files or databases: they contain personal data of competitors.

This is a project maintained without a guaranteed response time (see [LICENSE_EN.md](LICENSE_EN.md)).

## What is public by design

Match results and rankings, including competitor names and categories, can be read without logging in, both on the main page and through `GET /api/...`. This is not a vulnerability. Upload only data you are allowed to publish.

## Notes for operators

- Set a long random `SECRET_KEY` and serve the application over HTTPS with `SESSION_COOKIE_SECURE=1`.
- Early versions of the documentation listed a fixed default account with its password. It remains in the git history: change that password on any instance that still uses it.
- Details of authentication and sessions (in Polish): [spec/adr/003-auth-strategy.md](spec/adr/003-auth-strategy.md).
