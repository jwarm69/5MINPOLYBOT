"""Verify Polymarket CLOB API credentials and connectivity."""

from __future__ import annotations

import os
import sys


def main() -> None:
    api_key = os.getenv("POLY_CLOB_API_KEY", "")
    api_secret = os.getenv("POLY_CLOB_SECRET", "")
    api_passphrase = os.getenv("POLY_CLOB_PASSPHRASE", "")
    funder = os.getenv("POLY_FUNDER_ADDRESS", "")

    if not all([api_key, api_secret, api_passphrase]):
        print("ERROR: Missing Polymarket CLOB credentials.")
        print("Set POLY_CLOB_API_KEY, POLY_CLOB_SECRET, POLY_CLOB_PASSPHRASE in .env")
        print("See SETUP_GUIDE.md for instructions.")
        sys.exit(1)

    try:
        from py_clob_client.client import ClobClient
        from py_clob_client.clob_types import ApiCreds
    except ImportError:
        print("ERROR: py-clob-client not installed.")
        print("Run: pip install -e '.[execution]'")
        sys.exit(1)

    host = "https://clob.polymarket.com"
    chain_id = 137  # Polygon mainnet

    creds = ApiCreds(
        api_key=api_key,
        api_secret=api_secret,
        api_passphrase=api_passphrase,
    )

    print(f"Connecting to {host} ...")
    client = ClobClient(
        host,
        chain_id=chain_id,
        creds=creds,
        funder=funder or None,
    )

    try:
        # Test basic connectivity
        ok = client.get_ok()
        print(f"  Health check: {ok}")
    except Exception as e:
        print(f"ERROR: Health check failed: {e}")
        sys.exit(1)

    try:
        # Try to fetch server time
        ts = client.get_server_time()
        print(f"  Server time: {ts}")
    except Exception as e:
        print(f"  Warning: Could not get server time: {e}")

    print("\nConnection successful! Credentials are valid.")
    print(f"  Funder address: {funder or '(not set)'}")
    print("\nYou can now run: python -m 5MINPOLYBOT.main --paper")


if __name__ == "__main__":
    main()
