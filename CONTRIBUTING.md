# Contributing

Thanks for your interest. This is a small team project from the 2026 BGSU Hackathon; issues and pull requests are welcome.

## Before you start

- Work from the `public-demo` branch. `main` is the hackathon submission and stays as it was.
- Use only made-up data. Never commit real student names, notes or keys.
- For larger changes, open an issue first. The current focus is reliability and the items in [docs/roadmap.md](docs/roadmap.md).

## Set up

Follow [docs/installation.md](docs/installation.md).

## Before a pull request

Run the checks CI runs ([docs/testing.md](docs/testing.md)):

```powershell
cd backend_django; ..\.venv\Scripts\python.exe -m pytest -q; cd ..
cd frontend; npm test; npm run build; cd ..
```

And the browser tests if you changed a page (`npm run e2e`, see docs/testing.md).

## Rules the code follows

- **The coach approves everything.** AI output is a draft until the coach approves it.
- **Code does the math.** Dates, counts, sorting and status are computed in code, never by the model.
- **Every AI call goes through `backend/aivana.py`**, which checks Private mode and the budget and replaces names with codes.
  Don't call the Aivana API anywhere else.
- **Access is checked on the server.** A new `/api/` route needs a permission check; the security suite tests it automatically.
- **Escape everything** that comes from the server before putting it in the page. No inline scripts (the Content Security
  Policy blocks them).
- **Don't overstate.** If you add a feature, add it to [docs/features.md](docs/features.md) with its real status and test.

## Commits

Short, plain-language messages that say what changed and why.
