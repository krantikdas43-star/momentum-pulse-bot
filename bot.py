import time
import re
import requests
import feedparser
import yfinance as yf
from datetime import datetime, timedelta

# ==========================================
# TOMAR TELEGRAM DETAILS EKHANE BOSAO
# ==========================================
BOT_TOKEN = "9284890751:AAFSa0JpzAvAixGHrRMfFVGQTuakX695ge8"
CHAT_ID = "9195921022"

# ==========================================
# ALERT SETTINGS
# ==========================================
MIN_MOVE_PERCENT = 1.0      # +1.0% ba tar beshi move korle alert
WATCH_WINDOW_MINUTES = 15   # 15 minute dhore monitor korbe
CHECK_INTERVAL_SECONDS = 60 # Proti 60 second-e check korbe

# Free Indian Stock News RSS Feeds
RSS_FEEDS = {
    "ET Markets": "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms",
    "Moneycontrol": "https://www.moneycontrol.com/rss/marketreports.xml",
    "Livemint": "https://www.livemint.com/rss/markets",
    "Business Standard": "https://www.business-standard.com/rss/markets-106.rss",
    "CNBC-TV18": "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/market.xml",
    "Google News IN": "https://news.google.com/rss/search?q=NSE+OR+BSE+stock+surge+OR+order+win+OR+profit&hl=en-IN&gl=IN&ceid=IN:en",
}

# Positive News Keywords
POSITIVE_KEYWORDS = [
    "order win", "bags order", "wins order", "secures order", "contract",
    "profit jumps", "profit rises", "profit surges", "net profit up",
    "record sales", "record revenue", "strong q", "beats estimates",
    "dividend", "bonus issue", "stock split", "buyback",
    "approval", "usfda", "clearance", "patent",
    "partnership", "joint venture", "acquisition", "expansion", "launches",
    "upgrade", "target raised", "bullish", "surge", "rally", "breakout"
]

# Common Indian Stocks Mapping (Company Name -> NSE Symbol)
# Ekhane aro stock name:symbol jog korte parbe
STOCK_MAP = {
    "reliance": "RELIANCE.NS", "tcs": "TCS.NS", "infosys": "INFY.NS", "hdfc bank": "HDFCBANK.NS",
    "icici bank": "ICICIBANK.NS", "sbi": "SBIN.NS", "state bank": "SBIN.NS", "bharti airtel": "BHARTIARTL.NS",
    "itc": "ITC.NS", "l&t": "LT.NS", "larsen": "LT.NS", "bajaj finance": "BAJFINANCE.NS",
    "bajaj auto": "BAJAJ-AUTO.NS", "eicher": "EICHERMOT.NS", "tata motors": "TATAMOTORS.NS",
    "tata steel": "TATASTEEL.NS", "tata power": "TATAPOWER.NS", "adani power": "ADANIPOWER.NS",
    "adani ports": "ADANIPORTS.NS", "adani enterprises": "ADANIENT.NS", "jindal steel": "JINDALSTEL.NS",
    "jsw steel": "JSWSTEEL.NS", "hindalco": "HINDALCO.NS", "mahindra": "M&M.NS", "m&m": "M&M.NS",
    "maruti": "MARUTI.NS", "sun pharma": "SUNPHARMA.NS", "cipla": "CIPLA.NS", "dr reddy": "DRREDDY.NS",
    "ntpc": "NTPC.NS", "power grid": "POWERGRID.NS", "coal india": "COALINDIA.NS", "ongc": "ONGC.NS",
    "wipro": "WIPRO.NS", "hcl tech": "HCLTECH.NS", "tech mahindra": "TECHM.NS", "titan": "TITAN.NS",
    "asian paints": "ASIANPAINT.NS", "ultratech": "ULTRACEMCO.NS", "zomato": "ZOMATO.NS",
    "swiggy": "SWIGGY.NS", "bel": "BEL.NS", "hal": "HAL.NS", "bhel": "BHEL.NS", "irctc": "IRCTC.NS",
    "rvnl": "RVNL.NS", "irfc": "IRFC.NS", "suzlon": "SUZLON.NS", "vedanta": "VEDL.NS",
    "indigo": "INDIGO.NS", "trent": "TRENT.NS", "dixon": "DIXON.NS", "polycab": "POLYCAB.NS"
}

seen_news = set()
watchlist = {}  # {symbol: {"t0_price": float, "headline": str, "source": str, "expires": datetime}}


def send_telegram(message):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }
    try:
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"Telegram error: {e}")


def get_live_price(symbol):
    try:
        ticker = yf.Ticker(symbol)
        hist = ticker.history(period="1d", interval="1m")
        if not hist.empty:
            return float(hist["Close"].iloc[-1])
    except Exception as e:
        print(f"Price fetch error for {symbol}: {e}")
    return None


def find_stock_symbol(text):
    text_lower = text.lower()
    for name, symbol in STOCK_MAP.items():
        if re.search(rf"\b{re.escape(name)}\b", text_lower):
            return symbol
    return None


def is_positive_news(text):
    text_lower = text.lower()
    return any(kw in text_lower for kw in POSITIVE_KEYWORDS)


def scan_news():
    for source, url in RSS_FEEDS.items():
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:10]:
                title = entry.get("title", "")
                link = entry.get("link", "")
                if not title or title in seen_news:
                    continue

                seen_news.add(title)

                if is_positive_news(title):
                    symbol = find_stock_symbol(title)
                    if symbol and symbol not in watchlist:
                        t0_price = get_live_price(symbol)
                        if t0_price:
                            watchlist[symbol] = {
                                "t0_price": t0_price,
                                "headline": title,
                                "source": source,
                                "link": link,
                                "added_at": datetime.now(),
                                "expires": datetime.now() + timedelta(minutes=WATCH_WINDOW_MINUTES)
                            }
                            print(f"[WATCHING] {symbol} @ ₹{t0_price:.2f} | {source}: {title}")
        except Exception as e:
            print(f"RSS error ({source}): {e}")


def check_watchlist():
    now = datetime.now()
    to_remove = []

    for symbol, data in watchlist.items():
        if now > data["expires"]:
            to_remove.append(symbol)
            continue

        current_price = get_live_price(symbol)
        if not current_price:
            continue

        t0_price = data["t0_price"]
        pct_move = ((current_price - t0_price) / t0_price) * 100

        if pct_move >= MIN_MOVE_PERCENT:
            clean_sym = symbol.replace(".NS", "")
            msg = (
                f"🚀 <b>MOMENTUM ALERT (+{pct_move:.2f}%)</b>\n\n"
                f"<b>Stock:</b> {clean_sym}\n"
                f"<b>Source:</b> {data['source']}\n"
                f"<b>T0 Price:</b> ₹{t0_price:.2f} → <b>Now:</b> ₹{current_price:.2f}\n"
                f"<b>News:</b> {data['headline']}\n\n"
                f"<a href='{data['link']}'>Read Full News</a>"
            )
            send_telegram(msg)
            print(f"[ALERT SENT] {clean_sym} +{pct_move:.2f}%")
            to_remove.append(symbol)

    for sym in to_remove:
        watchlist.pop(sym, None)


def main():
    print("MomentumPulse Telegram Bot started!")
    send_telegram("✅ <b>MomentumPulse Bot Active!</b>\nTracking free Indian stock news for +1.0% moves in 15 mins.")

    while True:
        scan_news()
        check_watchlist()
        time.sleep(CHECK_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()