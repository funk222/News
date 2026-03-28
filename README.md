# News Dashboard

A lightweight daily news dashboard with gallery-style cards, article detail view, Chinese translation, and client-side TTS.

## Features
- Gallery home page with images + titles
- APAC page: `/apac`
- Detail page with translated Chinese text + original content
- Client-side Chinese TTS (browser speech synthesis)

## Run (local)
```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open: http://127.0.0.1:8505/

## Systemd (user service)
```ini
[Unit]
Description=Daily News Dashboard
After=network.target

[Service]
Type=simple
WorkingDirectory=/path/to/News
ExecStart=/path/to/News/.venv/bin/python /path/to/News/app.py
Restart=on-failure
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=default.target
```

## Notes
- Some sources may block scraping; paywalled sources are skipped.
- Translation uses `deep-translator`/`googletrans` (free). Consider a paid translation API for stability.
