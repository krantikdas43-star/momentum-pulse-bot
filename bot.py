import time
import os
import re
import calendar
import requests
import feedparser
import yfinance as yf
from datetime import datetime, timedelta, timezone

# ==========================================
# GITHUB SECRETS THEKE AUTOMATIC READ KORBE
# ==========================================
BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]

# ==========================================
# ALERT SETTINGS
# ==========================================
MIN_MOVE_PERCENT = 1.0      # Market hours-e +1.0% ba tar beshi move korle alert
WATCH_WINDOW_MINUTES = 15   # 15 minute dhore monitor korbe
CHECK_INTERVAL_SECONDS = 60 # Proti 60 second-e check korbe

IST = timezone(timedelta(hours=5, minutes=30))

# Hard Cutoff: 1st January 2027, 00:00 IST er ager kono news asbena
CUTOFF_DATE_IST = datetime(2027, 1, 1, 0, 0, 0, tzinfo=IST)

# Free Indian Stock News RSS Feeds
RSS_FEEDS = {
    "ET Markets": "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms",
    "Moneycontrol": "https://www.moneycontrol.com/rss/marketreports.xml",
    "Livemint": "https://www.livemint.com/rss/markets",
    "Business Standard": "https://www.business-standard.com/rss/markets-106.rss",
    "CNBC-TV18": "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/market.xml",
    "Google News IN": "https://news.google.com/rss/search?q=NSE+OR+BSE+stock+surge+OR+order+win+OR+contract+OR+profit&hl=en-IN&gl=IN&ceid=IN:en",
}

# Instant Order Alert Keywords (NO 1% check needed, always instant)
ORDER_KEYWORDS = [
    "order win", "wins order", "bags order", "secures order", "receives order",
    "received order", "work order", "purchase order", "letter of award", "loa",
    "bags contract", "wins contract", "secures contract", "contract win",
    "new order", "mega order", "order worth", "cr order", "crore order",
    "crore contract", "cr contract", "awarded contract", "awarded order"
]

# Negative Keywords (Ei shobdo thakle alert pathabe na, jemon order cancel)
NEGATIVE_KEYWORDS = [
    "cancel", "cancels", "cancelled", "canceled", "terminates", "terminated",
    "loses", "lost", "falls", "drops", "slumps", "plunges", "declines",
    "downgrade", "loss widens", "net loss", "penalty", "fraud"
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
    "data patterns": "DATAPATTNS.NS", "zen tech": "ZENTEC.NS", "kaynes": "KAYNES.NS",
    "shakti pumps": "SHAKTIPUMP.NS", "symbiotec": "SYMBIOTEC.NS"
}

seen_news = set()
watchlist = {}


def is_market_hours():
    now_ist = datetime.now(IST)
    if now_ist.weekday() > 4:  # Sat/Sun
        return False
    market_open = now_ist.replace(hour=9, minute=15, second=0, microsecond=0)
    market_close = now_ist.replace(hour=15, minute=30, second=0, microsecond=0)
    return market_open <= now_ist <= market_close


def get_entry_pub_time_ist(entry):
    """RSS entry theke publish timestamp (IST) ber kore."""
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return None
    utc_dt = datetime.fromtimestamp(calendar.timegm(parsed), tz=timezone.utc)
    return utc_dt.astimezone(IST)


def is_news_fresh_and_valid(entry):
    """
    Rule 1: 1st Jan 2027, 00:00 IST er ager kono news allow korbe na.
    Rule 2: News publish howar por next day 9:00 AM IST er moddhe hote hobe.
    """
    pub_ist = get_entry_pub_time_ist(entry)
    if not pub_ist:
        return False, None

    # Rule 1: Must be on or after 1st January 2027
    if pub_ist < CUTOFF_DATE_IST:
        return False, pub_ist

    # Rule 2: Deadline is next day at 9:00 AM IST
    next_day = pub_ist.date() + timedelta(days=1)
    deadline_ist = datetime(next_day.year, next_day.month, next_day.day, 9, 0, 0, tzinfo=IST)
    now_ist = datetime.now(IST)

    if now_ist > deadline_ist:
        return False, pub_ist

    return True, pub_ist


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


def extract_stock_name(title, symbol):
    if symbol:
        return symbol.replace(".NS", "")

    clean_title = re.split(r"\s+[-|]\s+", title)[0].strip()

    m1 = re.search(r"^([A-Z][A-Za-z0-9&.\s]{1,30}?)\s+(?:shares?|stocks?|bags?|wins?|secures?|receives?|jumps?|surges?|rallies?|hits?|gets?|falls?|slips?|soars?|zooms?)\b", clean_title)
    if m1:
        return m1.group(1).strip()

    m2 = re.search(r"\b(?:drive|lift|push|boost|send|help)\s+([A-Z][A-Za-z0-9&.\s]{1,30}?)\s+(?:\d+%|\d+\s+per\s+cent|higher|up|to\s+new)", clean_title)
    if m2:
        return m2.group(1).strip()

    m3 = re.search(r"^([A-Z][A-Za-z0-9&]+(?:\s+[A-Z][A-Za-z0-9&]+){0,2})[,:]", clean_title)
    if m3 and len(m3.group(1)) > 2:
        return m3.group(1).strip()

    return " ".join(clean_title.split()[:3])


def is_negative_news(text):
    text_lower = text.lower()
    return any(kw in text_lower for kw in NEGATIVE_KEYWORDS)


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
            for entry in feed.entries[:15]:
                title = entry.get("title", "").strip()
                link = entry.get("link", "")
                if not title or title in seen_news:
                    continue

                # Strict Date Filter check (1 Jan 2027+ & before next day 9 AM IST)
                is_valid, pub_ist = is_news_fresh_and_valid(entry)
                if not is_valid:
                    seen_news.add(title)
                    continue

                seen_news.add(title)

                if is_negative_news(title):
                    continue

                symbol = find_stock_symbol(title)
                stock_display = extract_stock_name(title, symbol)
                short_news = (title[:180] + "...") if len(title) > 180 else title
                time_str = pub_ist.strftime("%d %b, %I:%M %p")

                # 1. INSTANT ORDER ALERT
                if is_order_news(title):
                    msg = (
                        f"📦 <b>ORDER: {stock_display}</b>\n"
                        f"{short_news}\n"
                        f"🕒 {time_str} IST | <a href='{link}'>Read More</a>"
                    )
                    send_telegram(msg)
                    print(f"[ORDER SENT] {stock_display} ({time_str})")
                    continue

                # 2. POSITIVE NEWS LOGIC
                if is_positive_news(title):
                    if market_open:
                        if symbol and symbol not in watchlist:
                            t0_price = get_live_price(symbol)
                            if t0_price:
                                watchlist[symbol] = {
                                    "t0_price": t0_price,
                                    "headline": title,
                                    "source": source,
                                    "link": link,
                                    "time_str": time_str,
                                    "expires": datetime.now(IST) + timedelta(minutes=WATCH_WINDOW_MINUTES)
                                }
                                print(f"[WATCHING] {symbol} @ ₹{t0_price:.2f} | {time_str}")
                    else:
                        msg = (
                            f"📰 <b>{stock_display}</b>\n"
                            f"{short_news}\n"
                            f"🕒 {time_str} IST | <a href='{link}'>Read More</a>"
                        )
                        send_telegram(msg)
                        print(f"[NEWS SENT] {stock_display} ({time_str})")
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
                f"<b>T0 Price:</b> ₹{t0_price:.2f} → <b>Now:</b> ₹{current_price:.2f}\n"
                f"<b>News:</b> {data['headline']}\n"
                f"🕒 {data['time_str']} IST | <a href='{data['link']}'>Read Full News</a>"
            )
            send_telegram(msg)
            print(f"[ALERT SENT] {clean_sym} +{pct_move:.2f}%")
            to_remove.append(symbol)

    for sym in to_remove:
        watchlist.pop(sym, None)


def main():
    mode = "TRADING HOURS (1% Momentum + Orders)" if is_market_hours() else "AFTER-HOURS (Direct Positive News + Orders)"
    print(f"MomentumPulse started in mode: {mode}")

    # Startup check: Purono news skip kore nebe
    for source, url in RSS_FEEDS.items():
        try:
            feed = feedparser.parse(url)
            for entry in feed.entries[:15]:
                title = entry.get("title", "").strip()
                if title:
                    seen_news.add(title)
        except Exception as e:
            print(f"Initial load error ({source}): {e}")

    send_telegram(
        f"✅ <b>MomentumPulse Bot Active!</b>\n"
        f"Mode: {mode}\n"
        f"Filter: Only 1 Jan 2027+ news (expires next day 9:00 AM IST)"
    )

    while True:
        scan_news()
        check_watchlist()
        time.sleep(CHECK_INTERVAL_SECONDS)


if __name__ == "__main__":
    main()
