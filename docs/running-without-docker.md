# Running Without Docker

Watch runs directly with Python as well as with Docker Compose.

**Requires:** Python 3.11 or newer, and a signal-cli daemon if you want approvals you run yourself (the Signal scripts in `prod/` work only with the Docker setup).

```bash
git clone https://github.com/TIA568B/watch.git watch
cd watch

# Install dependencies
pip install -r requirements.txt

# Set up secrets and config
cp .env.example .env
# Edit .env: BRG_PIN, BRG_SIGNAL_URL, BRG_SIGNAL_ACCOUNT, BRG_SIGNAL_ADMIN
# For plain http:// on your LAN, also add BRG_HTTPS_ONLY=0, or logging in with a PIN fails

cp config.example.yaml config.yaml
# Edit config.yaml: watch_limits.timezone, and any other defaults

# Run
set -a; . ./.env; set +a
python main.py -c config.yaml
```

To keep it running in the background, use `screen`, `tmux`, or set up a systemd service.
