import os
import time
import requests
import statistics
import threading

BOT_TOKEN = os.getenv("BOT_TOKEN", "PASTE_YOUR_TOKEN_HERE")
BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"

def get_bybit():
    try:
        url = "https://api2.bybit.com/fiat/otc/item/online"
        payload = {"userId":"","tokenId":"USDT","currencyId":"NGN","payment":[],"side":"1","size":"10","page":"1","amount":"100000","authMaker":False,"canTrade":False}
        r = requests.post(url, json=payload, timeout=10)
        prices = [float(x["price"]) for x in r.json()["result"]["items"][:5]]
        return statistics.median(prices)
    except Exception as e:
        print("Bybit error:", e)
        return None

def get_binance():
    try:
        url = "https://p2p.binance.com/bapi/c2c/v2/friendly/c2c/adv/search"
        payload = {"asset":"USDT","fiat":"NGN","tradeType":"SELL","page":1,"rows":10,"payTypes":[],"publisherType":None}
        r = requests.post(url, json=payload, timeout=10)
        prices = [float(x["adv"]["price"]) for x in r.json()["data"][:5]]
        return statistics.median(prices)
    except Exception as e:
        print("Binance error:", e)
        return None

def get_kucoin():
    try:
        url = "https://www.kucoin.com/_api/otc/ad/list"
        params = {"currency":"USDT","legalCurrency":"NGN","side":"SELL","page":1,"pageSize":10}
        r = requests.get(url, params=params, headers={"User-Agent":"Mozilla/5.0"}, timeout=10)
        items = r.json().get("data", {}).get("list", [])
        prices = [float(x["price"]) for x in items[:5]]
        return statistics.median(prices) if prices else None
    except Exception as e:
        print("KuCoin error:", e)
        return None

def get_prices():
    b = get_bybit()
    bn = get_binance()
    k = get_kucoin()
    valid = [p for p in [b,bn,k] if p]
    if not valid:
        return None
    return {"bybit":b,"binance":bn,"kucoin":k,"median":statistics.median(valid),"average":sum(valid)/len(valid),"count":len(valid)}

def send(chat_id, text):
    try:
        requests.post(f"{BASE}/sendMessage", json={"chat_id":chat_id,"text":text}, timeout=10)
    except Exception as e:
        print("Send error:", e)

def fmt(p):
    return f"₦{p:,.2f}" if p else "N/A"

auto_chats = set()

def auto_loop():
    while True:
        time.sleep(3600) # 1 hour
        for chat_id in list(auto_chats):
            res = get_prices()
            if res:
                send(chat_id, f"⏰ Hourly Update\n💵 USDT/NGN Median: {fmt(res['median'])}\nBybit: {fmt(res['bybit'])} | Binance: {fmt(res['binance'])} | KuCoin: {fmt(res['kucoin'])}")

def main():
    print("Bot is running...")
    threading.Thread(target=auto_loop, daemon=True).start()
    offset = 0
    while True:
        try:
            r = requests.get(f"{BASE}/getUpdates", params={"offset":offset,"timeout":30}, timeout=40)
            updates = r.json().get("result", [])
            for u in updates:
                offset = u["update_id"] + 1
                msg = u.get("message", {})
                text = msg.get("text","")
                chat_id = msg.get("chat",{}).get("id")
                if not chat_id or not text: continue
                if text.startswith("/start"):
                    send(chat_id, "👋 Welcome to Naira P2P Bot\n\n/price - Get USDT/NGN price\n/auto - Hourly updates\n/stop - Stop auto")
                elif text.startswith("/price"):
                    send(chat_id, "Fetching P2P prices...")
                    res = get_prices()
                    if not res:
                        send(chat_id, "Sorry, could not fetch prices. Try again.")
                    else:
                        send(chat_id, f"💵 USDT/NGN P2P Price\n\nBybit: {fmt(res['bybit'])}\nBinance: {fmt(res['binance'])}\nKuCoin: {fmt(res['kucoin'])}\n\n📊 Median: {fmt(res['median'])}\n📈 Average: {fmt(res['average'])}\n\nBased on {res['count']} exchanges")
                elif text.startswith("/auto"):
                    auto_chats.add(chat_id)
                    send(chat_id, "✅ Auto updates ON. Every 1 hour.")
                elif text.startswith("/stop"):
                    auto_chats.discard(chat_id)
                    send(chat_id, "❌ Auto updates OFF.")
        except Exception as e:
            print("Polling error:", e)
            time.sleep(5)

if __name__ == "__main__":
    main() app.add_handler(CommandHandler("stoplive", stoplive))
    app.add_handler(CommandHandler("alert", alert))
    print("Bot is running...")
    app.run_polling()
