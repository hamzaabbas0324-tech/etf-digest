import os
import smtplib
from email.mime.text import MIMEText
from datetime import datetime, timezone, timedelta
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

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def fetch_price(ticker):
    """Live price from Stooq (free, no API key)."""
    url = f"https://stooq.com/q/l/?s={ticker.lower()}.us&f=sd2t2ohlcv&h&e=csv"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        rows = resp.text.strip().split("\n")
        if len(rows) < 2:
            return None
        fields = rows[0].split(",")
        values = rows[1].split(",")
        data = dict(zip(fields, values))
        close = data.get("Close")
        return float(close) if close and close != "N/D" else None
    except Exception:
        return None


def fetch_1y_return(ticker):
    """Trailing 1-year price return (excludes dividends) — historical fact, not a prediction."""
    url = f"https://stooq.com/q/d/l/?s={ticker.lower()}.us&i=d"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        lines = resp.text.strip().split("\n")
        closes = []
        for line in lines[1:]:
            parts = line.split(",")
            if len(parts) >= 5 and parts[4] not in ("", "N/D"):
                closes.append((parts[0], float(parts[4])))
        if len(closes) < 2:
            return None
        latest_close = closes[-1][1]
        cutoff = (datetime.now(timezone.utc) - timedelta(days=365)).strftime("%Y-%m-%d")
        past_closes = [c for d, c in closes if d <= cutoff]
        past_close = past_closes[-1] if past_closes else closes[0][1]
        return (latest_close / past_close - 1) * 100
    except Exception:
        return None


def build_report():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [f"Daily ETF Income Digest — {today}", "=" * 40, ""]
    for ticker, meta in FUNDS.items():
        price = fetch_price(ticker)
        price_str = f"${price:.2f}" if price else "price unavailable"
        ret_1y = fetch_1y_return(ticker)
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
