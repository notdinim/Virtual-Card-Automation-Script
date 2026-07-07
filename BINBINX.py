import requests
import argparse
import sys
import json
import os
import uuid
import subprocess
import webbrowser
import time

# --- FILE CONFIGURATION ---
CONFIG_FILE = 'config.json'
VIEWER_SCRIPT = 'secure_viewer.py'

# --- FLOAT API CONFIGURATION ---
# Docs: https://docs.floatfinancial.com/
API_BASE_URL = "https://api.floatfinancial.com/v1"

def load_config():
    """Loads API token and default IDs from the local configuration file."""
    if not os.path.exists(CONFIG_FILE):
        return {"api_key": None, "user_id": None, "submission_policy_id": None}

    with open(CONFIG_FILE, 'r') as f:
        return json.load(f)

def save_config(config_data):
    """Saves API token and default IDs back to the local configuration file."""
    with open(CONFIG_FILE, 'w') as f:
        json.dump(config_data, f, indent=4)

# --- API HELPERS ---

def api_headers(config, idempotent=False):
    """Builds the authorization headers for a Float API request."""
    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json",
    }
    if idempotent:
        # Float requires a unique idempotency key on write requests
        headers["X-Idempotency-Key"] = str(uuid.uuid4())
    return headers

def api_request(method, path, config, params=None, body=None, idempotent=False):
    """Makes a request to the Float API and returns the parsed JSON response."""
    url = f"{API_BASE_URL}{path}"
    try:
        response = requests.request(
            method,
            url,
            headers=api_headers(config, idempotent=idempotent),
            params=params,
            json=body,
            timeout=30,
        )
    except requests.RequestException as e:
        print(f"Network error calling Float API: {e}")
        sys.exit(1)

    if not response.ok:
        try:
            detail = response.json()
        except ValueError:
            detail = response.text
        print(f"Float API error ({response.status_code}): {detail}")
        sys.exit(1)

    return response.json()

def format_money(money):
    """Formats a Float money object ({'value': cents, 'currency': 'CAD'}) for display."""
    if not money:
        return "N/A"
    amount = money.get("value", 0) / 100
    currency = money.get("currency", "")
    return f"${amount:,.2f} {currency}"

# --- CORE CARD FUNCTIONS ---

def get_or_select_user(config):
    """
    Returns the configured Float user ID, otherwise picks the first user
    on the account and saves it to config.
    """
    user_id = config.get("user_id")
    if user_id:
        print(f"Using existing Float User: {user_id}")
        return user_id

    print("No User ID found in config. Fetching users from Float...")
    data = api_request("GET", "/users", config)
    users = data.get("items", [])

    if not users:
        print("Error: No users found on this Float account.")
        sys.exit(1)

    user = users[0]
    config["user_id"] = user["id"]
    save_config(config)
    print(f"*** Selected and saved User: {user.get('email', user['id'])} ({user['id']}) ***")
    print("(Run --users to see all users, and --set-user to pick a different one.)")
    return user["id"]

def get_or_select_policy(config):
    """
    Returns the configured submission policy ID, otherwise picks the first
    submission policy on the account and saves it to config.
    """
    policy_id = config.get("submission_policy_id")
    if policy_id:
        print(f"Using existing Submission Policy: {policy_id}")
        return policy_id

    print("No Submission Policy ID found in config. Fetching policies from Float...")
    data = api_request("GET", "/submission-policies", config)
    policies = data.get("items", [])

    if not policies:
        print("Error: No submission policies found on this Float account.")
        sys.exit(1)

    policy = policies[0]
    config["submission_policy_id"] = policy["id"]
    save_config(config)
    print(f"*** Selected and saved Submission Policy: {policy.get('name', policy['id'])} ({policy['id']}) ***")
    print("(Run --policies to see all policies, and --set-policy to pick a different one.)")
    return policy["id"]

def create_virtual_card(purpose_name, monthly_limit_cents, config):
    """
    Creates a NEW virtual card with a recurring monthly limit.
    """
    user_id = get_or_select_user(config)
    policy_id = get_or_select_policy(config)

    body = {
        "name": purpose_name,
        "currency": "CAD",
        "user_id": user_id,
        "submission_policy_id": policy_id,
        "description": purpose_name,
        "limits": [
            {
                "type": "RECURRING",
                "amount_cents": monthly_limit_cents,
                "reload_interval": "MONTHLY",
                "description": "Monthly spending limit",
            }
        ],
    }

    card = api_request("POST", "/cards", config, body=body, idempotent=True)

    # IMPORTANT: This output is where you get the Card ID and details!
    print("\n--- New Virtual Card Generated ---")
    print(f"Card ID: {card['id']}")
    print(f"Name: {card.get('name')}")
    print(f"Last 4 Digits: {card.get('last_four_digits') or 'Pending'}")
    print(f"Network: {card.get('card_network')}")
    print(f"Type: {card.get('type')}")
    print(f"State: {card.get('paused_state')} / {card.get('activation_state')}")
    print(f"Limit: {format_money(card.get('limit'))} / month")
    print(f"Spending Power: {format_money(card.get('spending_power'))}")
    # NOTE: Full card number/CVV can only be revealed in the Float dashboard
    print("\nView the full card number and CVV at: https://app.floatfinancial.com")

def list_card_transactions(card_id, config):
    """
    Retrieves and prints recent transactions for a specific Card ID.
    Float's API does not support filtering by card server-side, so we
    fetch recent transactions and filter locally.
    """
    data = api_request(
        "GET", "/card-transactions", config,
        params={"page_size": 1000, "order_by": "-created_at"},
    )

    transactions = [
        tx for tx in data.get("items", [])
        if tx.get("card", {}).get("id") == card_id
    ][:10]  # 10 most recent for this card

    print(f"\n--- Transactions for Card ID: {card_id} ---")

    if not transactions:
        print("No transactions found for this card.")
        return

    for tx in transactions:
        merchant = tx.get("merchant") or {}
        merchant_name = merchant.get("name") or merchant.get("raw_name") or "Unknown Merchant"

        print(f"  > TX ID: {tx['id']}")
        print(f"    Amount: {format_money(tx.get('total'))}")
        print(f"    Merchant: {merchant_name}")
        print(f"    Type: {tx.get('type', 'UNKNOWN')}")
        print(f"    Review Status: {tx.get('review_status', 'N/A')}")
        print(f"    Date: {tx.get('created_at')}")

def list_active_cards(config):
    """
    Lists all currently active (non-paused) cards on the Float account.
    """
    data = api_request(
        "GET", "/cards", config,
        params={"page_size": 1000, "order_by": "-created_at"},
    )

    cards = [c for c in data.get("items", []) if c.get("paused_state") == "ACTIVE"]

    print("\n--- Active Cards ---")

    if not cards:
        print("No active cards found.")
        return

    for card in cards:
        user = card.get("user") or {}
        print(f"  > Card ID: {card['id']}")
        print(f"    Name: {card.get('name')}")
        print(f"    Last 4: {card.get('last_four_digits') or 'Pending'}")
        print(f"    Owner: {user.get('email', 'Unknown')}")
        print(f"    Type: {card.get('type')}")
        print(f"    Limit: {format_money(card.get('limit'))}"
              + (f" / {card['reload_interval'].lower()}" if card.get('reload_interval') else ""))
        print(f"    Spending Power: {format_money(card.get('spending_power'))}")
        print("-" * 40)

def set_card_limit(card_id, monthly_limit_cents, config):
    """
    Sets a new recurring monthly spending limit on an existing card.
    """
    body = {
        "card_id": card_id,
        "type": "RECURRING",
        "amount_cents": monthly_limit_cents,
        "reload_interval": "MONTHLY",
        "description": "Updated monthly spending limit",
    }
    limit = api_request("POST", "/card-limits", config, body=body, idempotent=True)

    print(f"\n--- Limit Updated for Card {card_id} ---")
    print(f"Limit ID: {limit.get('id')}")
    print(f"Status: {limit.get('status')}")
    print(f"Amount: ${monthly_limit_cents / 100:,.2f} / month")

def get_float_balance(config):
    """
    Retrieves and displays the balances of all Float accounts.
    """
    data = api_request("GET", "/accounts", config)
    accounts = data.get("items", [])

    print("\n--- Float Account Balance ---")

    if not accounts:
        print("No accounts found.")
        return

    for account in accounts:
        print(f"  > Account ID: {account['id']}")
        print(f"    Type: {account.get('type')}")
        print(f"    Balance: {format_money(account.get('account_balance'))}")

def list_users(config):
    """Lists all users on the Float account (needed for card creation)."""
    data = api_request("GET", "/users", config)
    users = data.get("items", [])

    print("\n--- Float Users ---")
    if not users:
        print("No users found.")
        return

    for user in users:
        marker = " (default)" if user["id"] == config.get("user_id") else ""
        print(f"  > User ID: {user['id']}{marker}")
        print(f"    Email: {user.get('email', 'N/A')}")
        print("-" * 40)

def list_policies(config):
    """Lists all submission policies on the Float account (needed for card creation)."""
    data = api_request("GET", "/submission-policies", config)
    policies = data.get("items", [])

    print("\n--- Float Submission Policies ---")
    if not policies:
        print("No submission policies found.")
        return

    for policy in policies:
        marker = " (default)" if policy["id"] == config.get("submission_policy_id") else ""
        print(f"  > Policy ID: {policy['id']}{marker}")
        print(f"    Name: {policy.get('name', 'N/A')}")
        print("-" * 40)

def launch_secure_viewer():
    """
    Launches the secure_viewer.py script in a subprocess and opens the browser.
    """
    if not os.path.exists(VIEWER_SCRIPT):
        print(f"Error: {VIEWER_SCRIPT} not found in this directory.")
        return

    print("Launching Float Card Viewer...")
    try:
        # Start the Flask app as a separate process
        process = subprocess.Popen([sys.executable, VIEWER_SCRIPT])

        # Give it a moment to start up
        time.sleep(2)

        # Open the browser
        url = "http://127.0.0.1:5000"
        print(f"Opening browser to {url}...")
        webbrowser.open(url)

        print("\n--- Viewer is Running ---")
        print("Press Ctrl+C in this terminal to stop the server and exit.")

        # Keep the script running until user interrupts
        process.wait()

    except KeyboardInterrupt:
        print("\nStopping Card Viewer...")
        process.terminate()
    except Exception as e:
        print(f"Error launching viewer: {e}")

# --- COMMAND LINE INTERFACE (CLI) LOGIC ---

if __name__ == "__main__":

    # 1. Load configuration
    config = load_config()

    parser = argparse.ArgumentParser(
        description="Float Virtual Card Management Tool (https://docs.floatfinancial.com).",
        epilog="Use 'python BINBINX.py --help' to see this menu."
    )

    # Define actions
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        '--set-key',
        type=str,
        metavar='API_TOKEN',
        help='Set your Float API token (from Settings > Business Settings > Developers) and save it to config.json.'
    )
    group.add_argument(
        '--set-user',
        type=str,
        metavar='USER_ID',
        help='Set the default Float User ID used when creating cards.'
    )
    group.add_argument(
        '--set-policy',
        type=str,
        metavar='POLICY_ID',
        help='Set the default Submission Policy ID used when creating cards.'
    )
    group.add_argument(
        '--create',
        action='store_true',
        help='Create a new virtual card (default $30 CAD monthly limit).'
    )
    group.add_argument(
        '--setlimit',
        nargs=2,
        metavar=('CARD_ID', 'DOLLARS'),
        help='Set a new recurring monthly limit on a card, e.g. --setlimit <card_id> 50.'
    )
    group.add_argument(
        '--tsacs',
        type=str,
        metavar='CARD_ID',
        help='List the most recent transactions for a given Card ID (UUID).'
    )
    group.add_argument(
        '--alist',
        action='store_true',
        help='List all currently ACTIVE (non-paused) cards.'
    )
    group.add_argument(
        '--bal',
        action='store_true',
        help='Check your current Float account balance.'
    )
    group.add_argument(
        '--users',
        action='store_true',
        help='List all Float users (to pick a card owner with --set-user).'
    )
    group.add_argument(
        '--policies',
        action='store_true',
        help='List all submission policies (to pick one with --set-policy).'
    )
    group.add_argument(
        '--view',
        action='store_true',
        help='Launch the local Web Viewer to browse card details and transactions.'
    )

    args = parser.parse_args()

    # --- Execute Commands ---

    if args.set_key:
        # Command 1: SET API TOKEN
        config["api_key"] = args.set_key
        save_config(config)
        print(f"Float API token set and saved to {CONFIG_FILE}.")

    elif args.set_user:
        config["user_id"] = args.set_user
        save_config(config)
        print(f"Default User ID set and saved to {CONFIG_FILE}.")

    elif args.set_policy:
        config["submission_policy_id"] = args.set_policy
        save_config(config)
        print(f"Default Submission Policy ID set and saved to {CONFIG_FILE}.")

    else:
        # Check if the API token is available for commands requiring API access
        if not config.get("api_key"):
            print("Error: API token is not set. Please run: python BINBINX.py --set-key <YOUR_FLOAT_API_TOKEN>")
            sys.exit(1)

        if args.create:
            # Command 2: CREATE CARD
            print("Attempting to create a new card...")
            create_virtual_card("One-Time Online Purchase", 3000, config)

        elif args.setlimit:
            # Command 3: SET CARD LIMIT
            card_id, dollars = args.setlimit
            try:
                limit_cents = int(round(float(dollars) * 100))
            except ValueError:
                print("Error: DOLLARS must be a number, e.g. 50 or 49.99.")
                sys.exit(1)
            set_card_limit(card_id, limit_cents, config)

        elif args.tsacs:
            # Command 4: LIST TRANSACTIONS
            list_card_transactions(args.tsacs, config)

        elif args.alist:
            # Command 5: LIST ACTIVE CARDS
            list_active_cards(config)

        elif args.bal:
            # Command 6: CHECK BALANCE
            get_float_balance(config)

        elif args.users:
            # Command 7: LIST USERS
            list_users(config)

        elif args.policies:
            # Command 8: LIST SUBMISSION POLICIES
            list_policies(config)

        elif args.view:
            # Command 9: LAUNCH VIEWER
            launch_secure_viewer()
