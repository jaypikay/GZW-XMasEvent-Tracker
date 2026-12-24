# GZW Xmas Event Tracker

A small desktop widget (PySide6/Qt, Linux and Windows) that tracks the Gray Zone Warfare Xmas 2026 community event.

## Features

- Total community points, refreshed every 10 seconds
- Points per minute, averaged over the last 5 minutes
- Tier cards with progress bar, unlock state and rewards (collapsible)
- Contribution share per faction
- "On top" option to keep the window above other windows

## Installation

Requires Python 3.9+.

```sh
git clone https://github.com/jaypikay/GZW-XMasEvent-Tracker.git
cd GZW-XMasEvent-Tracker
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

```sh
python gzwevt.py
```

- **Refresh**: fetch data immediately.
- **On top**: pin the window above others.
- **▼ / ▶**: collapse or expand a tier. Your choice is kept across refreshes.

By default, the first unfinished tiers are expanded and later ones are collapsed.

## Configuration

Edit the constants at the top of `gzwevt.py`:

| Constant        | Default | Meaning                            |
|-----------------|---------|------------------------------------|
| `REFRESH_MS`    | 10000   | Refresh interval in milliseconds   |
| `RATE_WINDOW_S` | 300     | Window for the points/minute average (seconds) |

## Data source

Data comes from the public event endpoint at `grayzonewarfare.com` (`/api/community-events/xmas-2026`).
