import time
import re
import requests
import feedparser
import yfinance as yf
from datetime import datetime, timedelta, timezone

# ==========================================
# TOMAR TELEGRAM DETAILS EKHANE BOSAO
# ==========================================
BOT_TOKEN = "9284890751:AAFSa0JpzAvAixGHrRMfFVGQTuakX695ge8"
CHAT_ID = "T9195921022"

# ==========================================
# ALERT SETTINGS
# ==========================================
MIN_MOVE_PERCENT = 1.0      # +1.0% ba tar beshi move korle momentum alert
WATCH_WINDOW_MINUTES = 15   # 15 minute dhore monitor korbe
CHECK_INTERVAL_SECONDS = 60 # Proti 60 second-e check korbe

IST = timezone(timedelta(hours=5, minutes=30))

# Free Indian Stock News RSS Feeds
RSS_FEEDS = {
    "ET Markets": "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms",
    "Moneycontrol": "https://www.moneycontrol.com/rss/marketreports.xml",
    "Livemint": "https://www.livemint.com/rss/markets",
    "Business Standard": "https://www.business-standard.com/rss/markets-106.rss",
    "CNBC-TV18": "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/market.xml",
    "Google News IN": "https://news.google.com/rss/search?q=NSE+OR+BSE+stock+surge+OR+order+win+OR+contract+OR+profit&hl=en-IN&gl=IN&ceid=IN:en",
}

# Instant Order Alert Keywords (NO 1% check needed)
ORDER_KEYWORDS = [
    "order win", "wins order", "bags order", "secures order", "receives order",
    "received order", "work order", "purchase order", "letter of award", "loa",
    "bags contract", "wins contract", "secures contract", "contract win",
    "new order", "mega order", "order worth", "cr order", "crore order",
    "crore contract", "cr contract", "awarded contract", "awarded order"
]

# General Positive News Keywords
POSITIVE_KEYWORDS = [
    "profit jumps", "profit rises", "profit surges", "net profit up",
    "record sales", "record revenue", "strong q", "beats estimates",
    "dividend", "bonus issue", "stock split", "buyback",
    "approval", "usfda", "clearance", "patent",
    "partnership", "joint venture", "acquisition", "expansion", "launches",
    "upgrade", "target raised", "bullish", "surge", "rally", "breakout"
]

# Common Indian Stocks Mapping (Company Name -> NSE Symbol)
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
    "indigo": "INDIGO.NS", "trent": "TRENT.NS", "dixon": "DIXON.NS", "polycab": "POLYCAB.NS",
    "kec international": "KEC.NS", "kalpataru": "KPIL.NS", "nbcc": "NBCC.NS", "ircon": "IRCON.NS",
    "rail tel": "RAILTEL.NS", "railtel": "RAILTEL.NS", "ncc": "NCC.NS", "ashoka buildcon": "ASHOKA.NS",
    "dilip buildcon": "DBL.NS", "thermax": "THERMAX.NS", "cummins": "CUMMINSIND.NS", "siemens": "SIEMENS.NS",
    "abb": "ABB.NS", "cg power": "CGPOWER.NS", "triveni turbine": "TRITURBINE.NS", "mazagon": "MAZDOCK.NS",
    "cochin shipyard": "COCHINSHIP.NS", "garden reach": "GRSE.NS", "paras defence": "PARAS.NS",
    "data patterns": "DATAPATTNS.NS", "zen tech": "ZENTEC.NS", "kaynes": "KAYNES.NS"
}

seen_news = set()
watchlist = {}


def is_market_hours():
    now_ist = datetime.now(IST)
    # Monday=0, Friday=4, Saturday=5, Sunday=6
    if now_ist.weekday() > 4:
        return False
    market_open = now_ist.replace(hour=9, minute=15, second=0, microsecond=0)
    market_close = now_ist.replace(hour=15, minute=30, second=0, microsecond=0)
    return market_open <= now_ist <= market_close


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


def is_order_news(text):
    text_lower = text.lower()
    return any(kw in text_lower for kw in ORDER_KEYWORDS)


def is_positive_news(text):
    text_lower = text.lower()
    return any(kw in text_lower for kw in POSITIVE_KEYWORDS)


def scan_news():
    market_open = is_market_hours()

    for source, url in RSS_FEEDS.items():
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:10]:
                title = entry.get("title", "").strip()
                link = entry.get("link", "")
                if not title or title in seen_news:
                    continue

                seen_news.add(title)
                symbol = find_stock_symbol(title)
                stock_display = symbol.replace(".NS", "") if symbol else "Check Headline"
                short_news = (title[:180] + "...") if len(title) > 180 else title

                # 1. INSTANT ORDER ALERT (Always instant, market open or closed)
                if is_order_news(title):
                    msg = (
                        f"📦 <b>NEW ORDER ALERT</b>\n\n"
                        f"<b>Stock:</b> {stock_display}\n"
                        f"<b>News:</b> {short_news}\n"
                        f"<b>Source:</b> {source}\n"
                        f"<a href='{link}'>Read More</a>"
                    )
                    send_telegram(msg)
                    print(f"[ORDER ALERT SENT] {stock_display} | {short_news}")
                    continue

                # 2. POSITIVE NEWS LOGIC
                if is_positive_news(title):
                    if market_open:
                        # Trading hours: watch 15 mins for +1.0% move
                        if symbol and symbol not in watchlist:
                            t0_price = get_live_price(symbol)
                            if t0_price:
                                watchlist[symbol] = {
                                    "t0_price": t0_price,
                                    "headline": title,
                                    "source": source,
                                    "link": link,
                                    "expires": datetime.now(IST) + timedelta(minutes=WATCH_WINDOW_MINUTES)
                                }
                                print(f"[WATCHING] {symbol} @ ₹{t0_price:.2f} | {source}: {title}")
                    else:
                        # After-market / Weekend: Send positive news directly
                        msg = (
                            f"📰 <b>AFTER-HOURS POSITIVE NEWS</b>\n\n"
                            f"<b>Stock:</b> {stock_display}\n"
                            f"<b>News:</b> {short_news}\n"
                            f"<b>Source:</b> {source}\n"
                            f"<a href='{link}'>Read More</a>"
                        )
                        send_telegram(msg)
                        print(f"[AFTER-HOURS NEWS SENT] {stock_display} | {short_news}")
        except Exception as e:
            print(f"RSS error ({source}): {e}")


def check_watchlist():
    if not is_market_hours():
        watchlist.clear()
        return

    now = datetime.now(IST)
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
    mode = "TRADING HOURS (1% Momentum + Orders)" if is_market_hours() else "AFTER-HOURS (Direct Positive News + Orders)"
    print(f"MomentumPulse started in mode: {mode}")
    send_telegram(f"✅ <b>MomentumPulse Bot Active!</b>\nMode: {mode}")

    while True:
        scan_news()
        check_watchlist()
        time.sleep(CHECK_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
