# Setup Guide

Full walkthrough for getting Watch running. If you know Docker already, the [Quick Start in the README](../README.md#quick-start) may be all you need.

## Contents
- [Step 1: Install Watch](#step-1-install-watch)
- [Step 2: Start it up](#step-2-start-it-up)
- [Step 3: Set up approvals](#step-3-set-up-approvals)
- [Step 4: Make the child profile](#step-4-make-the-child-profile)
- [Step 5: Lock Down the Kid's Device](#step-5-lock-down-the-kids-device)
- [Using the Pre-Built Docker Image](#using-the-pre-built-docker-image)
- [Running Without Docker](#running-without-docker)
- [Optional extras](#optional-extras)

## Step 1: Install Watch

```bash
git clone https://github.com/TIA568B/watch.git watch
cd watch
cp .env.example .env
cp config.example.yaml config.yaml
```

Edit `.env`:

| Setting | What to put | Required? |
|---------|------------|-----------|
| `BRG_PIN` | A PIN the child enters to use the web UI. Leave empty to skip. | No |
| `BRG_BASE_URL` | The address the tablet uses, for example `http://192.168.1.100:8080`. Used for links in chat messages. | No |
| `BRG_HTTPS_ONLY` | Set to `0` only if the tablet will use plain `http://`. See [Open it on the tablet](#open-it-on-the-tablet). | For plain HTTP |

Edit `config.yaml`:

| Setting | What to put | Required? |
|---------|------------|-----------|
| `watch_limits.timezone` | Your time zone, for example `Europe/London`. The example file says `America/New_York`. Schedules, limits and bedtime use it. | Yes, in practice |
| `watch_limits.daily_limit_minutes` | The daily limit. The example file sets 120. `0` means no limit. | No |

`BRG_TIMEZONE` in `.env` has no effect while there is a `config.yaml`: see [which settings win](configuration.md#which-settings-win).

All settings are in the [Configuration Reference](configuration.md).

## Step 2: Start it up

There are two Compose files. Pick one; both use port 8080, so they can't run together.

| File | What runs | Use it when |
|------|-----------|-------------|
| `docker-compose.yml` | The web app only. No approvals. | You want to try Watch |
| `prod/docker-compose.prod.yml` | The web app and signal-cli | You want approvals. Go to [Step 3](#step-3-set-up-approvals) |

To try it:

```bash
docker compose up -d
```

```bash
docker compose logs -f                     # watch the log
docker compose down                        # stop
git pull && docker compose up -d --build   # update by hand
```

### Open it on the tablet

Both files publish the port on `127.0.0.1` only, so `http://<your-server-ip>:8080` does not answer from another device until you do one of these.

**HTTPS (recommended).** Put an HTTPS proxy in front. With [Tailscale](https://tailscale.com/) on the server and the tablet:

```bash
tailscale serve --bg --https=443 http://127.0.0.1:8080
```

Then open `https://<machine>.<tailnet>.ts.net` on the tablet. The offline screen needs HTTPS, and so does installing Watch as an app on Android.

**Plain HTTP on a trusted home network.** Only with `docker-compose.yml`:

1. In `docker-compose.yml`, change `"127.0.0.1:8080:8080"` to `"8080:8080"`.
2. In `.env`, set `BRG_HTTPS_ONLY=0`. Without it the browser drops the login cookie, and a correct PIN brings you back to the login page.
3. Run `docker compose up -d`, then open `http://<your-server-ip>:8080`.

## Step 3: Set up approvals

Approvals come from **ApprovalBot** on Signal. Without a Signal account Watch runs but sends no requests.

What you need:
- A phone number that can get an SMS or a call, for the bot's own Signal account. A separate number keeps your own account out of it.
- The production Compose file, which runs signal-cli next to the app on a private network. It is always HTTPS, so the tablet needs the HTTPS option above.

### First start

Run these from the repository folder. If you tried Watch in Step 2, run `docker compose down` first. The production setup has its own database, so it starts empty.

1. Make the settings file:

   ```bash
   cp prod/.env.example prod/.env && chmod 600 prod/.env
   ```

2. Edit `prod/.env`. This setup does not use `config.yaml`; every setting is a variable here.
   - `BRG_SESSION_SECRET`: the output of `openssl rand -hex 32`
   - `BRG_BASE_URL`: your own HTTPS address
   - `BRG_TIMEZONE`: add this line, for example `BRG_TIMEZONE=Europe/London`
   - `BRG_TODDLER_PROFILES`: `default` starts the first profile in the toddler view. Leave it empty for an older child.
3. Make the Home Assistant token file, which must exist even if you don't use Home Assistant: see [Create the token](home-assistant.md#1-create-the-token), and put the file at `prod/secrets/ha_token`.
4. Make the folder for `/update` requests:

   ```bash
   sudo install -d -m 2770 -o "$USER" -g 999 prod/requests
   ```

5. Build and start both services:

   ```bash
   bash -c 'source prod/lib.sh; DC up -d --build'
   ```

`prod/update.sh` is for later updates. It begins with a backup of the running app, so it can't do the first start.

### Connect Signal

With both services running:

1. Run `prod/signal_register.sh register <bot-number>`. Solve the captcha when asked.
2. Run `prod/signal_register.sh verify <bot-number> <admin1>,<admin2>`. Type the SMS code. This saves `BRG_SIGNAL_ACCOUNT` and `BRG_SIGNAL_ADMIN` in `prod/.env`.
3. Run `prod/signal_make_group.sh <admin1> <admin2>`. This makes the approvals group and saves `BRG_SIGNAL_GROUP_ID`.
4. On each phone, accept the group invite and send `/help`.

The scripts take admins as phone numbers (E.164, such as `+44...`). For a person who hides their number, add their Signal UUID to `BRG_SIGNAL_ADMIN` in `prod/.env` by hand. Only listed admins can approve or run commands. Full detail, including linking your own account: the Signal section of [PROD_RUNBOOK.md](../PROD_RUNBOOK.md#signal-approvals-and-admin-branch-kidsafe-signal).

Once `/update` is set up you can update by sending it in the approvals group. See [PROD_RUNBOOK.md](../PROD_RUNBOOK.md#update-from-chat-update).

## Step 4: Make the child profile

In the approvals group, send `/setup`. It walks you through profiles, time limits, channels and Shorts.

For a child who cannot read yet:

| Command | What it does |
|---------|-------------|
| `/child add <name>` | Make the profile |
| `/child toddler <name> on` | Turn on the toddler view: picture cards, one player, no typing |
| `/child gate <name> <1-5>` | Set how hard the parent-gate puzzle is |
| `/bedtime 18:30` | Bedtime mode starts at this time (the default is 18:30) |

On the tablet, open the web address, then **Add to Home Screen**. Watch opens full screen, and shows a picture-only screen when offline.

## Step 5: Lock Down the Kid's Device

Without this step, your kid can just open youtube.com in a browser or use the YouTube app and bypass Watch entirely. The recommended approach is to install Watch as a PWA and restrict browser access on the device.

### Android (Google Family Link)

1. **Install Watch as a PWA**: Open Chrome on the kid's tablet, go to your Watch address, tap the menu (three dots) > **Add to Home screen**. Over HTTPS this creates a standalone app. Over plain HTTP it is only a Chrome shortcut, which stops working when you block Chrome in step 3.
2. **Set up Family Link**: Install [Google Family Link](https://families.google.com/familylink/) on your phone and the kid's tablet.
3. **Block browser apps**: In Family Link, go to **Controls** > **App limits** and block Chrome, Samsung Internet, and any other browser apps. The Watch PWA will continue to work — it runs in its own app container.
4. **Block the YouTube app**: Also block the YouTube and YouTube Kids apps if installed.

### iOS / iPad (Screen Time)

1. **Install Watch as a PWA**: Open Safari, go to your Watch address, tap **Share** > **Add to Home Screen**.
2. **Enable Screen Time**: Go to **Settings** > **Screen Time** > **Content & Privacy Restrictions** > **Content Restrictions** > **Web Content**.
3. **Limit websites**: Choose **Allowed Websites Only** and add your Watch URL (for example `http://192.168.1.100:8080`). This blocks all other web browsing while keeping the PWA functional.

### DNS blocking (optional second layer)

DNS blocking closes a gap the app itself cannot: a second device, or a browser tab that simply goes to youtube.com directly. Whether it works depends on which embed origin Watch is using.

**With the default `youtube-nocookie.com` embeds**, it works. Block `www.youtube.com` and allow only what the embedded player needs:

```
@@||youtube-nocookie.com^
@@||googlevideo.com^
@@||ytimg.com^
```

The player loads from `youtube-nocookie.com`, and YouTube's own site does not serve pages on that domain — so blocking `www.youtube.com` stops direct browsing without stopping playback.

**With `BRG_EMBED_HOST=https://www.youtube.com`**, it cannot work. Playback requires allowing `www.youtube.com`, and DNS cannot tell an embedded player apart from a browser tab — same domain, same query. On that setting, use the device-level controls above instead.

**The tradeoff.** Nocookie embeds drop the signed-in Google session, so YouTube's bot detection may show "Sign in to confirm you're not a bot" on anonymous embedded playback. If that appears, switch to `https://www.youtube.com` ([how](configuration.md#player-embed-origin)) and restart — at the cost of the DNS enforcement described above.

DNS blocking is bypassed by encrypted DNS (DoH), which most browsers enable without admin rights, and by a phone hotspot or VPN. Treat it as a layer, not a wall — the device-level controls above are what actually hold.

## Using the Pre-Built Docker Image

If you don't want to build from source, you can pull the pre-built image from GitHub Container Registry. It is published by the Docker Publish workflow when a release is made, so it exists only once this repository has a release. Until then, build from source as in Step 1. It supports both `amd64` and `arm64` (for example a Raspberry Pi).

```bash
docker pull ghcr.io/tia568b/watch:latest
```

Then use the example compose file instead of building locally:

```bash
# Download config and env templates
curl -O https://raw.githubusercontent.com/TIA568B/watch/main/config.example.yaml
curl -O https://raw.githubusercontent.com/TIA568B/watch/main/.env.example
curl -O https://raw.githubusercontent.com/TIA568B/watch/main/docker-compose.example.yml

# Set up your config
cp config.example.yaml config.yaml
cp .env.example .env
# Edit .env: BRG_PIN
# Edit config.yaml: watch_limits.timezone

# Start it
docker compose -f docker-compose.example.yml up -d
```

This file runs the web app only and publishes port 8080 on your network. For plain HTTP, add `- BRG_HTTPS_ONLY=0` under `environment:`, or logging in with a PIN fails.

To update to a new version:
```bash
docker compose -f docker-compose.example.yml pull
docker compose -f docker-compose.example.yml up -d
```

## Running Without Docker

See [Running Without Docker](running-without-docker.md) for a plain Python setup.

## Optional extras

| Extra | Where |
|-------|-------|
| Home Assistant card and sensors | [home-assistant.md](home-assistant.md) |
| Backups, rollback, `/update`, scheduled jobs | [PROD_RUNBOOK.md](../PROD_RUNBOOK.md) |
| Security scans (SCA, SAST, DAST) | [Security tooling in the README](../README.md#security-tooling) |
| Problems | [troubleshooting.md](troubleshooting.md) |
