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
