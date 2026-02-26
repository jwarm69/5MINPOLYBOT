# Polymarket API Setup Guide

## Step 1: Create Polymarket Account
- Go to https://polymarket.com and sign up
- Complete any required verification

## Step 2: Connect a Polygon Wallet
- Use MetaMask or the embedded Polymarket wallet
- Note your wallet address — this is your `POLY_FUNDER_ADDRESS`

## Step 3: Fund Your Wallet
- Bridge USDC to the Polygon network
- Ensure sufficient balance for trading + gas

## Step 4: Generate CLOB API Credentials
Option A — Via py-clob-client:
```python
from py_clob_client.client import ClobClient
from py_clob_client.clob_types import ApiCreds

host = "https://clob.polymarket.com"
chain_id = 137  # Polygon mainnet
client = ClobClient(host, key=YOUR_PRIVATE_KEY, chain_id=chain_id)
creds = client.create_or_derive_api_creds()
print(creds)  # → ApiCreds(api_key=..., api_secret=..., api_passphrase=...)
```

Option B — Polymarket UI settings page (if available)

## Step 5: Configure Environment
```bash
cp .env.example .env
# Edit .env with your credentials
```

## Step 6: Verify Connection
```bash
python -m 5MINPOLYBOT.test_connection
```

## Step 7: Start Paper Trading
```bash
docker-compose up -d redis
python -m 5MINPOLYBOT.main --paper
```
