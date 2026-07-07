# Float Virtual Card Automation Script

A command-line tool for business owners to **create and manage virtual credit cards through the [Float](https://floatfinancial.com) API** — without clicking through the dashboard. Issue a spend-limited virtual card in seconds, check balances, review transactions, and browse your cards in a local web viewer.

## What It Does

- **Create virtual cards** with a recurring monthly spending limit in one command
- **Set or update spending limits** on existing cards
- **List all active cards** with their limits and remaining spending power
- **View recent transactions** for any card
- **Check your Float account balance**
- **Browse cards visually** in a local web viewer (`--view`) that runs entirely on your machine

The project has three files that work together:

```
┌─────────────────┐     reads/writes      ┌──────────────┐
│   BINBINX.py    │ ◄──────────────────►  │ config.json  │
│  (CLI tool)     │                       │ (your token) │
└───────┬─────────┘                       └──────▲───────┘
        │ --view launches                        │ reads
        ▼                                        │
┌─────────────────┐                       ┌──────┴────────────┐
│  Your browser   │ ◄──── localhost ────► │ secure_viewer.py  │
│                 │                       │ (Flask server)    │
└─────────────────┘                       └───────┬───────────┘
                                                  │ HTTPS + Bearer token
                                                  ▼
                                    ┌──────────────────────────────┐
                                    │  Float API                   │
                                    │  api.floatfinancial.com/v1   │
                                    └──────────────────────────────┘
```

## Requirements

- **Python 3.8+** — [python.org/downloads](https://www.python.org/downloads/)
- **Python packages:** `requests` and `flask`
  ```
  pip install requests flask
  ```
- **A Float account with API access.** Generate an API token by logging in to [app.floatfinancial.com](https://app.floatfinancial.com) as an Administrator → **Settings** → scroll to **Business Settings** → **Developers**.

## Setup

1. Download or clone this folder.
2. Install the dependencies:
   ```
   pip install requests flask
   ```
3. Save your Float API token (one time only):
   ```
   python BINBINX.py --set-key YOUR_FLOAT_API_TOKEN
   ```

That's it. The token is stored in `config.json` in this folder. The first time you create a card, the script also auto-selects a card owner (Float user) and submission policy and saves those too — you can change them later (see below).

## Commands

| Command                                    | What it does                                               |
| ------------------------------------------ | ---------------------------------------------------------- |
| `python BINBINX.py --set-key TOKEN`        | Save your Float API token to `config.json`                 |
| `python BINBINX.py --create`               | Create a new virtual card ($30 CAD/month limit by default) |
| `python BINBINX.py --setlimit CARD_ID 50`  | Set a card's recurring monthly limit (in dollars)          |
| `python BINBINX.py --alist`                | List all active (non-paused) cards                         |
| `python BINBINX.py --tsacs CARD_ID`        | Show the 10 most recent transactions for a card            |
| `python BINBINX.py --bal`                  | Show your Float account balance(s)                         |
| `python BINBINX.py --users`                | List the users on your Float account                       |
| `python BINBINX.py --set-user USER_ID`     | Choose which user new cards belong to                      |
| `python BINBINX.py --policies`             | List your submission policies                              |
| `python BINBINX.py --set-policy POLICY_ID` | Choose which submission policy new cards use               |
| `python BINBINX.py --view`                 | Launch the local web viewer in your browser                |
| `python BINBINX.py --help`                 | Show all commands                                          |

### Example: create a card

```
> python BINBINX.py --create

--- New Virtual Card Generated ---
Card ID: 550e8400-e29b-41d4-a716-446655440000
Name: One-Time Online Purchase
Last 4 Digits: 4242
Network: Visa
Type: VIRTUAL
State: ACTIVE / UNACTIVATED
Limit: $30.00 CAD / month
```

## The Web Viewer

```
python BINBINX.py --view
```

This starts a small local web server and opens `http://127.0.0.1:5000` in your browser. Pick any card from the dropdown to see its details, limits, spending power, owner, and recent transactions.

**Security note:** the viewer runs only on your computer. Your API token stays inside the Python server — the browser never sees it.

## Limitations (Float API)

These are restrictions of Float's public API, not of this script:

- **Full card numbers and CVVs cannot be retrieved via the API.** To reveal them, open the card in the [Float dashboard](https://app.floatfinancial.com). The viewer shows the last 4 digits only.
- **Cards cannot be cancelled or paused via the API** — do that in the Float dashboard.
- Float's card-creation and card-limit endpoints are marked **BETA**, so their behaviour may change.

## Files

| File               | Purpose                                          |
| ------------------ | ------------------------------------------------ |
| `BINBINX.py`       | The main command-line tool                       |
| `secure_viewer.py` | The local web viewer (launched by `--view`)      |
| `config.json`      | Your saved API token and default user/policy IDs |

⚠️ **Keep `config.json` private** — it contains your API token, which grants access to your Float account. Never commit it to a public repository or share it.
