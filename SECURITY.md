# Security

## Reporting a problem

Please report security problems privately, not in a public issue. Use GitHub's **Report a vulnerability** button on the
repository's Security tab, or contact the maintainers listed in the README. Include the steps to reproduce and what you
expected. We aim to reply within a week.

Please don't test against someone else's installation, and use only made-up data.

## Supported versions

Only the latest commit on `public-demo` gets fixes. The hackathon submission on `main` is kept as it was submitted.

## What is protected, and what isn't

See [docs/privacy-and-security.md](docs/privacy-and-security.md) for the controls, the tests that check them, and the
known limits. In short: access rules are enforced on the server and tested on every route; Private mode is on by default;
names are replaced by codes before any AI call; data is encrypted at rest when a key is set. No independent security
review has been done.

## Keys and demo passwords

- Never commit `backend/.env`. It is ignored by git; only `backend/.env.example` with empty values is committed.
- The demo accounts created on a local install use a public, documented password (`docs/installation.md`) and exist only
  for trying the app with made-up data. The online demo creates its accounts with random passwords.
