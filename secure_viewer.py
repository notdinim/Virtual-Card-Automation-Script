import requests
import json
import os
from flask import Flask, render_template_string, jsonify

# --- CONFIGURATION ---

# Docs: https://docs.floatfinancial.com/

API_BASE_URL = "https://api.floatfinancial.com/v1"

# Load your Float API token from the existing config file
if os.path.exists('config.json'):
    with open('config.json', 'r') as f:
        config = json.load(f)
        FLOAT_API_TOKEN = config.get('api_key')
else:
    print("Error: config.json not found. Run the card issuer script first.")
    exit(1)

if not FLOAT_API_TOKEN:
    print("Error: API token not set. Run: python BINBINX.py --set-key <YOUR_FLOAT_API_TOKEN>")
    exit(1)

app = Flask(__name__)

def float_get(path, params=None):
    """Makes an authenticated GET request to the Float API (token never leaves this server)"""
    response = requests.get(
        f"{API_BASE_URL}{path}",
        headers={"Authorization": f"Bearer {FLOAT_API_TOKEN}"},
        params=params,
        timeout=30,
    )
    response.raise_for_status()
    return response.json()

# htlm code for secure viewing
HTML_PAGE = """
<!DOCTYPE html>
<html>
<head>
    <title>Float Card Viewer</title>
    <style>
        body { font-family: sans-serif; padding: 40px; background: #f6f9fc; }
        .container { max-width: 640px; margin: 0 auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
        select, input { width: 100%; padding: 10px; margin: 10px 0; border: 1px solid #ccc; border-radius: 4px; box-sizing: border-box; font-size: 15px; }
        button { background: #2f5bea; color: white; padding: 10px 20px; border: none; border-radius: 4px; cursor: pointer; width: 100%; font-size: 16px; }
        button:hover { background: #2448bd; }
        .card-display { margin-top: 20px; padding: 20px; background: #f8f9fa; border-radius: 4px; border: 1px solid #e9ecef; display: none; }
        .field { margin-bottom: 10px; }
        .label { font-weight: bold; color: #8898aa; font-size: 12px; text-transform: uppercase; }
        .value { font-family: monospace; font-size: 18px; color: #32325d; }
        .note { margin-top: 15px; font-size: 13px; color: #8898aa; }
        .note a { color: #2f5bea; }
        #error-message { color: #e25950; margin-top: 10px; display: none; }
        table { width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 14px; }
        th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid #e9ecef; }
        th { color: #8898aa; font-size: 12px; text-transform: uppercase; }
        h3 { margin-bottom: 0; color: #32325d; }
    </style>
</head>
<body>
    <div class="container">
        <h2>Float Card Viewer</h2>
        <p>Select a card to view its details and recent transactions.</p>

        <select id="card-select">
            <option value="">Loading cards...</option>
        </select>
        <button id="reveal-btn">View Card Details</button>
        <div id="error-message"></div>

        <div id="card-result" class="card-display">
            <div class="field">
                <div class="label">Card Name</div>
                <div class="value" id="name-display">-</div>
            </div>
            <div class="field">
                <div class="label">Card Number</div>
                <div class="value" id="pan-display">**** **** **** ****</div>
            </div>
            <div class="field">
                <div class="label">Network / Type</div>
                <div class="value" id="network-display">-</div>
            </div>
            <div class="field">
                <div class="label">Status</div>
                <div class="value" id="status-display">-</div>
            </div>
            <div class="field">
                <div class="label">Limit</div>
                <div class="value" id="limit-display">-</div>
            </div>
            <div class="field">
                <div class="label">Spending Power</div>
                <div class="value" id="power-display">-</div>
            </div>
            <div class="field">
                <div class="label">Owner</div>
                <div class="value" id="owner-display">-</div>
            </div>

            <h3>Recent Transactions</h3>
            <table id="tx-table">
                <thead>
                    <tr><th>Date</th><th>Merchant</th><th>Amount</th><th>Type</th></tr>
                </thead>
                <tbody id="tx-body"></tbody>
            </table>

            <div class="note">
                Float's API does not expose the full card number or CVV.
                To reveal them, open this card in the
                <a href="https://app.floatfinancial.com" target="_blank">Float dashboard</a>.
            </div>
        </div>
    </div>

    <script>
        const cardSelect = document.getElementById('card-select');
        const revealBtn = document.getElementById('reveal-btn');
        const errorMsg = document.getElementById('error-message');
        const resultDiv = document.getElementById('card-result');

        function money(m) {
            if (!m) return 'N/A';
            return '$' + (m.value / 100).toLocaleString(undefined, {minimumFractionDigits: 2}) + ' ' + m.currency;
        }

        // Load the card list into the dropdown on page load
        async function loadCards() {
            try {
                const response = await fetch('/api/cards');
                const data = await response.json();
                if (data.error) throw new Error(data.error);

                cardSelect.innerHTML = '';
                if (data.cards.length === 0) {
                    cardSelect.innerHTML = '<option value="">No cards found</option>';
                    return;
                }
                for (const card of data.cards) {
                    const opt = document.createElement('option');
                    opt.value = card.id;
                    const last4 = card.last_four_digits ? ' •••• ' + card.last_four_digits : '';
                    opt.textContent = card.name + last4 + ' (' + card.paused_state + ')';
                    cardSelect.appendChild(opt);
                }
            } catch (err) {
                errorMsg.textContent = err.message;
                errorMsg.style.display = 'block';
            }
        }

        revealBtn.addEventListener('click', async () => {
            const cardId = cardSelect.value;
            if (!cardId) return;

            revealBtn.textContent = "Loading...";
            errorMsg.style.display = 'none';
            resultDiv.style.display = 'none';

            try {
                // Ask our local Python server, which calls Float with the API token
                const response = await fetch('/api/cards/' + cardId);
                const data = await response.json();
                if (data.error) throw new Error(data.error);

                const card = data.card;
                document.getElementById('name-display').textContent = card.name || '-';
                document.getElementById('pan-display').textContent =
                    card.last_four_digits ? '**** **** **** ' + card.last_four_digits : 'Pending';
                document.getElementById('network-display').textContent =
                    (card.card_network || '?') + ' / ' + (card.type || '?');
                document.getElementById('status-display').textContent =
                    card.paused_state + ' / ' + card.activation_state;
                document.getElementById('limit-display').textContent =
                    money(card.limit) + (card.reload_interval ? ' / ' + card.reload_interval.toLowerCase() : '');
                document.getElementById('power-display').textContent = money(card.spending_power);
                document.getElementById('owner-display').textContent =
                    card.user ? card.user.email : '-';

                const txBody = document.getElementById('tx-body');
                txBody.innerHTML = '';
                if (data.transactions.length === 0) {
                    txBody.innerHTML = '<tr><td colspan="4">No transactions found.</td></tr>';
                } else {
                    for (const tx of data.transactions) {
                        const row = document.createElement('tr');
                        const merchant = tx.merchant ? (tx.merchant.name || tx.merchant.raw_name) : 'Unknown';
                        row.innerHTML =
                            '<td>' + (tx.created_at || '').slice(0, 10) + '</td>' +
                            '<td></td>' +
                            '<td>' + money(tx.total) + '</td>' +
                            '<td>' + (tx.type || '') + '</td>';
                        row.cells[1].textContent = merchant; // set as text to avoid HTML injection
                        txBody.appendChild(row);
                    }
                }

                resultDiv.style.display = 'block';

            } catch (err) {
                errorMsg.textContent = err.message;
                errorMsg.style.display = 'block';
            } finally {
                revealBtn.textContent = "View Card Details";
            }
        });

        loadCards();
    </script>
</body>
</html>
"""

# --- ROUTES ---

@app.route('/')
def index():

    """Serves the card viewer page."""
    return render_template_string(HTML_PAGE)

@app.route('/api/cards')
def api_cards():

    """Returns all cards on the Float account for the dropdown"""
    try:
        data = float_get("/cards", params={"page_size": 1000, "order_by": "-created_at"})
        return jsonify({"cards": data.get("items", [])})
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route('/api/cards/<card_id>')
def api_card_details(card_id):
    """
    
    Returns the details of one card plus its recent transactions
    The Float API token never leaves this server
    """
    try:
        card = float_get(f"/cards/{card_id}")

        # filter teansactions locally
        tx_data = float_get(
            "/card-transactions",
            params={"page_size": 1000, "order_by": "-created_at"},
        )
        transactions = [
            tx for tx in tx_data.get("items", [])
            if (tx.get("card") or {}).get("id") == card_id
        ][:10]

        return jsonify({"card": card, "transactions": transactions})

    except Exception as e:
        return jsonify({"error": str(e)}), 400

if __name__ == '__main__':
    print("Starting Float Card Viewer...")
    print("Open your browser and go to: http://127.0.0.1:5000")
    app.run(port=5000)
