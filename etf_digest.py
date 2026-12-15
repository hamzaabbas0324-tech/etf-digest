import os
import time
import smtplib
from email.mime.text import MIMEText
from datetime import datetime, timezone
import requests

# Reference data — updated manually (yields/expense ratios move slowly).
# Last updated: Dec 2026. Edit this table whenever you want fresher numbers.
FUNDS = {
    "SCHD": {"desc": "Dividend/value (your core holding)", "expense": 0.06, "yield_pct": 3.5, "freq": "Quarterly"},
    "JEPI": {"desc": "S&P 500 covered call", "expense": 0.35, "yield_pct": 9.4, "freq": "Monthly"},
    "JEPQ": {"desc": "Nasdaq-100 covered call", "expense": 0.35, "yield_pct": 11.4, "freq": "Monthly"},
    "XYLD": {"desc": "S&P 500 pure buy-write", "expense": 0.60, "yield_pct": 11.1, "freq": "Monthly"},
    "QYLD": {"desc": "Nasdaq-100 pure buy-write", "expense": 0.60, "yield_pct": 12.0, "freq": "Monthly"},
    "SPYI": {"desc": "S&P 500 options income", "expense": 0.68, "yield_pct": 12.1, "freq": "Monthly"},
    "IQQQ": {"desc": "Nasdaq-100 high income", "expense": 0.55, "yield_pct": 9.93, "freq": "Monthly"},
    "PFFA": {"desc": "Leveraged preferred stock", "expense": 1.53, "yield_pct": 10.0, "freq": "Monthly"},
}

API_KEY = os.environ["TWELVE_DATA_KEY"]


def fetch_price(ticker):
    """Live price from Twelve Data (free API key)."""
    url = f"https://api.twelvedata.com/price?symbol={ticker}&apikey={API_KEY}"
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        price = data.get("price")
        return float(price) if price else None
    except Exception:
        return None


def fetch_1y_return(ticker):
    """Trailing 1-year price return (excludes dividends) — historical fact, not a prediction."""
    url = (
        f"https://api.twelvedata.com/time_series?symbol={ticker}"
        f"&interval=1day&outputsize=260&apikey={API_KEY}"
    )
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        data = resp.json()
        values = data.get("values")
        if not values or len(values) < 2:
            return None
        closes = [float(v["close"]) for v in reversed(values)]  # oldest -> newest
        return (closes[-1] / closes[0] - 1) * 100
    except Exception:
        return None


def build_report():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [f"Daily ETF Income Digest — {today}", "=" * 40, ""]
    for ticker, meta in FUNDS.items():
        price = fetch_price(ticker)
        time.sleep(8)  # stay under the free plan's 8-requests-per-minute limit
        price_str = f"${price:.2f}" if price else "price unavailable"

        ret_1y = fetch_1y_return(ticker)
        time.sleep(8)
        ret_str = f"{ret_1y:+.1f}% (trailing 1yr, price only)" if ret_1y is not None else "unavailable"

        lines.append(
            f"{ticker} — {meta['desc']}\n"
            f"  Price: {price_str} | 1yr return: {ret_str} | Reference yield: ~{meta['yield_pct']}% | "
            f"Expense ratio: {meta['expense']}% | Pays: {meta['freq']}"
        )
        lines.append("")
    lines.append(
        "Reference yields/expense ratios are manually maintained (they move slowly) — "
        "edit the FUNDS table in etf_digest.py to refresh them."
    )
    lines.append(
        "1yr return is historical price movement only (no dividends included) — "
        "it tells you what happened, not what will happen."
    )
    lines.append("")
    lines.append(
        "Informational only, not financial advice. Higher yields usually mean capped "
        "growth or added risk (return-of-capital, leverage). Past performance doesn't "
        "predict future returns."
    )
    return "\n".join(lines)


def send_email(body):
    msg = MIMEText(body)
    msg["Subject"] = f"Daily ETF Digest — {datetime.now(timezone.utc).strftime('%Y-%m-%d')}"
    msg["From"] = os.environ["EMAIL_ADDRESS"]
    msg["To"] = os.environ["TO_EMAIL"]

    with smtplib.SMTP("smtp.gmail.com", 587) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(os.environ["EMAIL_ADDRESS"], os.environ["EMAIL_PASSWORD"])
        server.send_message(msg)


if __name__ == "__main__":
    report = build_report()
    print(report)
    send_email(report)
