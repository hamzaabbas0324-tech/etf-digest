import os
import time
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

API_KEY = os.environ["TWELVE_DATA_KEY"]
NEWS_API_KEY = os.environ.get("FINNHUB_API_KEY", "")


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
        closes = [float(v["close"]) for v in reversed(values)]
        return (closes[-1] / closes[0] - 1) * 100
    except Exception:
        return None


def fetch_news(ticker, days_back=3):
    """Recent real headlines for this ticker (Finnhub free tier). May be empty — ETFs get less dedicated news coverage than individual stocks, which is normal, not a bug."""
    if not NEWS_API_KEY:
        return []
    today = datetime.now(timezone.utc).date()
    from_date = (today - timedelta(days=days_back)).strftime("%Y-%m-%d")
    to_date = today.strftime("%Y-%m-%d")
    url = (
        f"https://finnhub.io/api/v1/company-news?symbol={ticker}"
        f"&from={from_date}&to={to_date}&token={NEWS_API_KEY}"
    )
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        articles = resp.json()
        return articles if isinstance(articles, list) else []
    except Exception:
        return []


def build_report():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    lines = [f"Daily ETF Income Digest — {today}", "=" * 40, ""]

    news_counts = {}
    news_by_ticker = {}

    for ticker, meta in FUNDS.items():
        price = fetch_price(ticker)
        time.sleep(8)  # stay under Twelve Data's free 8-requests-per-minute limit
        price_str = f"${price:.2f}" if price else "price unavailable"

        ret_1y = fetch_1y_return(ticker)
        time.sleep(8)
        ret_str = f"{ret_1y:+.1f}% (trailing 1yr, price only)" if ret_1y is not None else "unavailable"

        articles = fetch_news(ticker)
        time.sleep(2)
        news_counts[ticker] = len(articles)
        news_by_ticker[ticker] = articles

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

    # --- Most newsworthy section ---
    lines.append("")
    lines.append("Most newsworthy today (by headline count, last 3 days)")
    lines.append("-" * 40)
    top_tickers = sorted(news_counts, key=news_counts.get, reverse=True)[:2]
    if news_counts[top_tickers[0]] == 0:
        lines.append("No fresh headlines found for any of these funds in the last 3 days.")
    else:
        for ticker in top_tickers:
            if news_counts[ticker] == 0:
                continue
            lines.append(f"\n{ticker} — {news_counts[ticker]} headline(s)")
            for a in news_by_ticker[ticker][:3]:
                headline = (a.get("headline") or "").strip()
                source = a.get("source", "unknown source")
                link = a.get("url", "")
                lines.append(f"  - {headline} ({source})")
                if link:
                    lines.append(f"    {link}")
    lines.append("")
    lines.append(
        "This ranks funds by how much news coverage they got, not by predicted "
        "performance. More headlines doesn't mean 'better' — read them yourself."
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
