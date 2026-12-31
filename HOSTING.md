# Hosting the Household App on your own PC

This runs the whole app (React front end, FastAPI backend, worker, PostgreSQL and
Redis) on one computer with Docker, and uses **Tailscale** to give it an HTTPS
address that your iPad and phones can reach at home or away. Nothing is opened to
the public internet.

```
iPad / phone ──HTTPS──▶ Tailscale ──▶ your PC :8080 ──▶ web (nginx) ──/api──▶ api ─┬─ db (Postgres)
                                                                       worker ─────┴─ redis
```

## What you need

- A PC that stays on (see step 6).
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows or Mac) or Docker Engine (Linux).
- A free [Tailscale](https://tailscale.com/download) account, with the app installed on the PC **and** on each iPad/phone.

## 1. Get the code

```bash
git clone https://github.com/mikl81/Household-App.git
cd Household-App
```

## 2. Create your settings file

Copy `.env.example` to `.env` (same folder as `compose.yaml`) and fill in the two
secrets with long random strings. In PowerShell you can make one with:

```powershell
-join ((1..48) | ForEach-Object { '{0:x}' -f (Get-Random -Max 16) })
```

or on Mac/Linux: `openssl rand -hex 32`. Keep `.env` private; it is already git-ignored.

## 3. Start the app

```bash
docker compose up -d --build
```

The first build takes a few minutes. When it finishes, open <http://localhost:8080>
on the PC. `http://localhost:8080/api/health` should say `{"status":"ok"}`.

The `migrate` service creates/updates the database tables and then exits; that is
expected. Check everything else is running with `docker compose ps`.

## 4. Turn on HTTPS with Tailscale

The iPad only installs the app properly over HTTPS.

1. In the [Tailscale admin console → DNS](https://login.tailscale.com/admin/dns),
   make sure **MagicDNS** is on and click **Enable HTTPS**.
2. On the PC, in a terminal (PowerShell as Administrator on Windows):

   ```bash
   tailscale serve --bg 8080
   ```

   It prints your address, something like `https://my-pc.tail1234.ts.net`. The
   setting survives restarts. `tailscale serve status` shows it again;
   `tailscale serve reset` turns it off.
3. The first visit can take a few seconds while Tailscale gets the certificate.

## 5. Install on the iPad

1. Install Tailscale on the iPad and sign in with the same account.
2. Open the `https://…ts.net` address in **Safari**.
3. Tap **Share → Add to Home Screen**. Open it from the Home Screen icon.

To give another family member access, invite them to your tailnet from the
Tailscale admin console (or share just this machine with them).

## 6. Keep it running

- **Don't let the PC sleep.** Windows: Settings → System → Power → *When plugged in,
  put my device to sleep after* → **Never**. Mac: System Settings → Energy →
  *Prevent automatic sleeping*.
- **Start with the PC.** Docker Desktop → Settings → General → *Start Docker Desktop
  when you sign in*. Every container has `restart: unless-stopped`, so the app comes
  back on its own once Docker is running. Tailscale starts with Windows by default.
- Windows Update restarts are fine: everything comes back after you sign in.

## 7. Import from Google Calendar (optional)

The app can import entries from people's Google calendars and save them as its own
events, tasks, errands, chores and bills. It only asks Google for permission to read. You register the app with Google once; then each person
connects their own account in Settings.

You need your `https://….ts.net` address from step 4. Google accepts only an
exact match, so use it the same way everywhere, with no slash at the end.

1. In the [Google Cloud console](https://console.cloud.google.com/projectcreate),
   create a project, for example "Household app".
2. Turn on the [Google Calendar API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com)
   for that project.
3. Open the [Google Auth Platform](https://console.cloud.google.com/auth/overview)
   and fill in the app name and your email. For the audience, choose **External**.
   (*Personal* also exists, but it lets in only the one account that created the
   project, and can't be changed later.)
4. Under **Audience**, press **Publish app**. If you leave it on *Testing*, Google
   ends every connection after 7 days. If the button is greyed out, save the
   **Branding** page first.
5. Under **Clients**, create a client of type **Web application**. Under
   **Authorized redirect URIs**, add your address followed by `/api/google/callback`:

   ```
   https://my-pc.tail1234.ts.net/api/google/callback
   ```

   Copy the client ID and secret straight away. Google shows the secret only once.
6. Put all three in `.env` on the PC. Never commit them or paste them in a chat:

   ```
   HH_PUBLIC_URL=https://my-pc.tail1234.ts.net
   HH_GOOGLE_CLIENT_ID=…
   HH_GOOGLE_CLIENT_SECRET=…
   ```
7. Run `docker compose up -d`. Open the app at its `ts.net` address (not
   `127.0.0.1`), then go to **Settings → Google Calendar → Connect my Google Calendar**.

Google warns that it hasn't verified the app. That is expected for an app you
registered yourself: choose to continue, and leave both permissions ticked. Then
tick the calendars to import. Everyone at home sees what they bring in.

- `redirect_uri_mismatch`: the address in step 5 and `HH_PUBLIC_URL` differ. A
  change at Google can take from five minutes to a few hours to work.
- "Google didn't answer as expected": see `docker compose logs api`. Usually the
  Calendar API from step 2 is off.
- Connecting from the Home Screen app on an iPad may end in "You weren't signed in"
  if the iPad opens Google's page in a separate browser. Connect from a browser on
  the PC or phone instead; the entries then show on every device.
- Keep `HH_SECRET_KEY` the same. It protects the stored Google access, so after
  changing it everyone has to connect again.

## 8. Bank transactions (optional)

The app can read new transactions from your bank accounts through [Plaid](https://plaid.com), once an hour.
Plaid sees the accounts you connect and their transactions. It can't move money, and the app never sees your
bank password. New transactions come up on the Budget page to be filed, and stores you've filed the same way twice are added by themselves.

**The free Trial plan allows 10 bank connections, ever.** One connection is one sign-in at one bank, with all its
accounts. Disconnecting doesn't give one back, and connecting the same bank twice uses two, so try everything with Plaid's
fake banks first.

1. Check that Plaid covers your banks in its [coverage list](https://plaid.com/docs/institutions/).
2. Create an account in the [Plaid dashboard](https://dashboard.plaid.com/signup) for the free Trial plan.
   You accept Plaid's agreement and verify your identity there. Plaid says most people are approved automatically.
3. In the dashboard, find the API settings and add your address to the **Allowed redirect URIs**, with a slash at the end:

   ```
   https://my-pc.tail1234.ts.net/
   ```
4. Copy the client ID and the **Sandbox** secret from the dashboard's keys page. Put them in `.env` on the PC. Never commit them or
   paste them in a chat:

   ```
   HH_PUBLIC_URL=https://my-pc.tail1234.ts.net
   HH_PLAID_CLIENT_ID=…
   HH_PLAID_SECRET=…
   HH_PLAID_ENV=sandbox
   ```
5. Run `docker compose up -d`. Open the app at its `ts.net` address, then go to **Settings → Bank accounts → Connect a bank**.
   Settings says *Test mode*. Pick *First Platypus Bank* and sign in as `user_transactions_dynamic` with any password.
6. When that works, disconnect the fake bank. Then change to the **Production** secret and `HH_PLAID_ENV=production`,
   run `docker compose up -d` again and connect your real banks.

- Connect from a browser on the PC. On an iPad, the Home Screen app may send you to a different browser for your bank's page.
- If a bank asks you to sign in again, press **Sign in again** under it. That doesn't use another connection.
- Keep `HH_SECRET_KEY` the same. Without the old one, each bank has to be disconnected and connected again, which uses
  another of the 10. The app can't end the old access then, so end it yourself at [my.plaid.com](https://my.plaid.com).
- Disconnect real banks before changing `HH_PLAID_ENV` back to `sandbox`. In test mode the app can't end their access.

## Updating

```bash
git pull
docker compose up -d --build
```

Database changes are applied automatically by `migrate`. Open the app on the iPad
once afterwards so it picks up the new version.

## Backups

Your data lives in Docker volumes (`household_pgdata`, `household_uploads`).
Make a database backup with:

```bash
docker compose exec -T db pg_dump -U household household > backup-$(date +%F).sql
```

(PowerShell: `docker compose exec -T db pg_dump -U household household > backup.sql`.)
Restore into a fresh install with
`docker compose exec -T db psql -U household household < backup.sql`.
Copy backups somewhere other than the PC.

## Useful commands

| What | Command |
|---|---|
| See what's running | `docker compose ps` |
| Follow logs | `docker compose logs -f api worker` |
| Stop everything | `docker compose down` (data is kept) |
| Delete everything incl. data | `docker compose down -v` (careful!) |

## Notes

- Port 8080 is only reachable from the PC itself; other devices go through Tailscale.
  Change it with `WEB_PORT` in `.env` (and in the `tailscale serve` command).
- Prefer a public web address instead? Cloudflare Tunnel can point at the same
  port 8080, but then anyone can reach the sign-in page, so add Cloudflare Access
  in front of it.
- **First time:** open the app and choose *New here? Set up a household*. Then add the
  other people in Settings, and set an email and password for each one who should sign in.
- **Current limitation:** reading statement pictures isn't set up yet, so *Upload
  statement* says so and saves nothing. Add transactions by hand for now.
