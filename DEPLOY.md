# Putting the online demo on the internet (Render, free plan)

This puts a **public demo** of the Django version online, so anyone with the link can look around.

- **Free.** It uses one Render *free* web service and no database service, so nothing is charged.
- **Made-up data only.** The demo starts with a fresh made-up team every time it starts or wakes, and again every
  night. It never uses your own computer's notebook or database.
- **No passwords.** Visitors press **View as coach** or **View as player**.
- **No AI and no cost.** Private mode is always on and no Aivana key is set on Render, so no AI call can be made.
  A server-side guard also blocks every AI call in demo mode unless `DEMO_AI_ALLOWED=1` *and* both hard token limits
  are set, so a key added by mistake still sends nothing. `render.yaml` sets `DEMO_AI_ALLOWED=0`.
- **$0, always.** Never add a payment method to the Render or GitHub account. Without one, Render suspends free
  services at the monthly limits (bandwidth, hours, build minutes) instead of billing. No custom domain is needed.
- **Locked down.** Uploads, deleting, invites, sign-ups and account changes are turned off. Typing notes, chat,
  the calendar, the film room and strategy boards all work, and visitors' changes disappear at the next reset.
- **A private copy per visitor.** "View as coach" / "View as player" gives each browser its own copy of the made-up
  team (a small SQLite file, about 0.7 MB), so visitors never see each other's changes. "Reset my demo" in the banner
  puts it back. Copies unused for 2 hours are deleted, at most 40 exist at once (the next visitor is asked to try
  again in a few minutes), and all of them go at every reset. Live chat updates come by polling every 5 seconds
  instead of a WebSocket, because the copies share user numbers.
- **No live AI.** The Mode menu is fixed to "Prepared results · no live AI": Find homework, recaps, briefs and Ask
  show prepared examples or results made by code, labelled as such. No AI tokens are used, and the server blocks any
  AI call in demo mode anyway.
- **Speaker grouping works in the visitor's browser.** The Docker build downloads the free models (about 20 MB to
  the visitor, once; browsers keep them for 30 days). The server never receives audio. Render Free includes limited
  bandwidth each month; if it runs out, Render suspends the demo until the next month instead of billing.
- **Calls are off.** Voice and video calls across the internet need a TURN relay server, which the free demo doesn't
  have, so the call buttons are hidden.
- A banner and the sign-in page say "Demo with made-up data", with the team picInfiniti credit.

What the free plan means (from Render's free-plan page, December 2026):
- The site **goes to sleep after 15 minutes without visitors**. The next visitor waits **about a minute** while it
  wakes up. That visitor gets a freshly reset demo.
- There are 750 free hours a month, which is enough for one always-available demo.
- Files on the server are wiped on every restart or wake. That's why the demo uses SQLite and reseeds itself.

---

## What you need

1. A **GitHub** account with this repository. The branch to deploy is `public-demo`.
2. A **Render** account. Sign up at <https://render.com> with *GitHub*. The free plan doesn't charge. Render's page
   says free services are suspended, not billed, if you go over the free limits and haven't added a payment method.
   If Render asks for a card anyway, you can stop there and decide.

Nothing secret has to be typed anywhere. Render makes the Django secret key by itself, and **no Aivana key goes on
Render**.

---

## Step by step

### 1. Push the `public-demo` branch to GitHub (you approve this)

From the `falcon-django` folder:

```powershell
git push -u origin public-demo
```

This only adds the branch. It doesn't change `main`.

### 2. Create the service from the Blueprint

1. Go to <https://dashboard.render.com> and sign in.
2. Click **New +** (top right), then **Blueprint**.
3. Under **Connect a repository**, click **Connect GitHub** if it asks. Allow Render to see **only this repository**
   (choose *Only select repositories*), then pick it.
4. Render finds `render.yaml`. If it asks for a branch, choose **`public-demo`**.
5. Check the summary. It should list **one web service, `falcon-follow-up-demo`, plan Free**, and no database.
6. Click **Apply** (or **Deploy Blueprint**).
7. Wait for the first build. It takes about 5–10 minutes the first time. The log ends with
   `Listening on TCP address 0.0.0.0:10000`.

### 3. Open it

1. In the dashboard, click **falcon-follow-up-demo**.
2. The address is at the top, for example `https://falcon-follow-up-demo.onrender.com`. Open it.
3. You should see **Try the demo**, with **View as coach** and **View as player**.

Share that link with people. If the page takes about a minute the first time, it was asleep and is waking up.

### 4. Later updates

`autoDeploy` is off, so nothing changes on the site unless you ask for it. After you push new commits to
`public-demo`, open the service and click **Manual Deploy → Deploy latest commit**.

### Turning it off

Open the service, then **Settings → Suspend Web Service** (or **Delete Web Service** to remove it completely).

---

## Checks after it's up

- `https://<your-address>/healthz` shows `ok`.
- `https://<your-address>/api/health` shows `"demo": true` and `"private_mode": true`.
- Sign in as the coach, open **Chat**, and send a message. It appears without reloading, so the live connection
  works.
- Try deleting a note. You get "Deleting is off in the online demo."

## Optional: an event logo

To show a logo you have permission to use (for example the hackathon's or the ACM chapter's), save it as
`frontend/public/assets/event-logo.png`, commit, push, and deploy. It appears next to the credit on the sign-in page
only when the file exists. The demo build leaves out the university's athletics logo and the stadium photo on purpose.

## Settings it uses (already in `render.yaml`)

| Setting | Value | Why |
|---|---|---|
| `DEMO_MODE` | `1` | Demo rules, demo buttons, made-up data |
| `DJANGO_SECRET_KEY` | generated by Render | Signs sessions; never shown |
| `COOKIE_SECURE` | `1` | Secure cookies, HTTPS only, HSTS |
| `ALLOWED_HOSTS` | `.onrender.com` | Your Render address |
| `CSRF_TRUSTED_ORIGINS` | `https://*.onrender.com` | Forms and API calls from your Render address |
| `DEMO_RESET_HOUR_UTC` | `8` | Nightly reset at 08:00 UTC (3 am US Eastern) |
| `PORT` | `10000` | Where the server listens |
| `DEMO_AI_ALLOWED` | `0` | Keeps every AI call blocked in the demo |
| `DEMO_SANDBOXES` | `1` (default) | A private copy of the made-up team per visitor; `0` = one shared demo |
| `DEMO_SANDBOX_MAX` | `40` (default) | Most copies at once (about 0.7 MB each) |
| `DEMO_SANDBOX_IDLE_MINUTES` | `120` (default) | A copy unused this long is deleted |

Not set, on purpose: `AIVANA_API_KEY` (no AI in the demo) and `DATABASE_URL` (the free demo uses SQLite inside the
container). Render's free Postgres is deleted 30 days after creation, so it is not used. For a real, lasting version later, add a PostgreSQL database and set `DATABASE_URL` to it. The code
already supports that. That is a separate, non-demo setup.

## Running the same thing on your computer (optional)

With Docker Desktop installed, from the `falcon-django` folder:

```powershell
docker build -t falcon-demo .
```

```powershell
docker run --rm -p 10000:10000 -e DEMO_MODE=1 -e DJANGO_SECRET_KEY=local-only-change-me falcon-demo
```

Then open <http://localhost:10000>.
