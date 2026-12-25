import os
import re
import statistics
import requests
from datetime import time
from zoneinfo import ZoneInfo
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

# ================= SETTINGS =================
BOT_TOKEN = os.getenv("BOT_TOKEN", "PASTE_YOUR_TOKEN_HERE")
WAT = ZoneInfo("Africa/Lagos")

# Store settings per user
user_settings = {}

def get_user(chat_id):
    if chat_id not in user_settings:
        user_settings[chat_id] = {
            "times": [time(5, 0, tzinfo=WAT), time(11, 0, tzinfo=WAT), time(17, 0, tzinfo=WAT), time(23, 0, tzinfo=WAT)],
            "alert_pct": 5.0,
            "last_price": None,
            "alert_on": False,
        }
    return user_settings[chat_id]

# ================= BYBIT P2P =================
def get_bybit_p2p(side):
    """
    side = "1" = SELL adverts (you BUYING USDT)
    side = "0" = BUY adverts (you SELLING USDT)
    """
    try:
        url = "https://api2.bybit.com/fiat/otc/item/online"
        payload = {
            "userId": "",
            "tokenId": "USDT",
            "currencyId": "NGN",
            "payment": [],
            "side": side,
            "size": "10",
            "page": "1",
            "amount": "100000",
            "authMaker": False,
            "canTrade": False
        }
        r = requests.post(url, json=payload, timeout=10)
        items = r.json()["result"]["items"]
        prices = [float(x["price"]) for x in items[:10]]
        return statistics.median(prices)
    except Exception as e:
        print(f"Bybit error: {e}")
        return None

def get_both_prices():
    buy = get_bybit_p2p("1")
    sell = get_bybit_p2p("0")
    return buy, sell

def format_msg(buy, sell, title="Bybit P2P - USDT/NGN"):
    spread = buy - sell
    return (
        f"💵 *{title}*\n\n"
        f"🟢 Buy: ₦{buy:,.2f}\n"
        f"🔴 Sell: ₦{sell:,.2f}\n"
        f"↔️ Spread: ₦{spread:,.2f}\n\n"
        f"Source: Bybit P2P (Median of top 10 adverts)"
    )

# ================= TIME PARSER =================
def parse_time_str(s):
    s = s.strip().lower().replace(" ", "")
    # 5am / 5pm / 11am / 5:30pm
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?(am|pm)$", s)
    if m:
        h = int(m.group(1))
        mm = int(m.group(2) or 0)
        ap = m.group(3)
        if ap == "pm" and h != 12:
            h += 12
        if ap == "am" and h == 12:
            h = 0
        return time(h, mm, tzinfo=WAT)
    # 17:00 / 17 / 5:00
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?$", s)
    if m:
        h = int(m.group(1))
        mm = int(m.group(2) or 0)
        if 0 <= h <= 23 and 0 <= mm <= 59:
            return time(h, mm, tzinfo=WAT)
    return None

# ================= COMMANDS =================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Bybit P2P Naira Bot\n\n"
        "📊 Price:\n"
        "/price - Get price now\n"
        "/live - Real-time updates every 2 mins\n"
        "/stoplive - Stop real-time\n\n"
        "⏰ Auto Times:\n"
        "/auto - Use default 5am, 11am, 5pm, 11pm WAT\n"
        "/settime 8am 2pm 9pm - Set your own times\n"
        "/mytimes - See your current times\n"
        "/stop - Stop auto\n\n"
        "🚨 Alerts:\n"
        "/alert 5 - Alert if price moves 5%\n"
        "/alert 10 - Alert if price moves 10%\n"
        "/alert off - Turn alerts off"
    )

async def price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Fetching Bybit P2P...")
    buy, sell = get_both_prices()
    if not buy or not sell:
        await update.message.reply_text("Could not fetch from Bybit. Try again.")
        return
    await update.message.reply_text(format_msg(buy, sell), parse_mode="Markdown")

# --- AUTO TIMES ---
async def auto_job(context: ContextTypes.DEFAULT_TYPE):
    buy, sell = get_both_prices()
    if buy and sell:
        msg = "⏰ *Scheduled Update*\n\n" + format_msg(buy, sell)
        await context.bot.send_message(chat_id=context.job.chat_id, text=msg, parse_mode="Markdown")

def schedule_auto_jobs(context, chat_id):
    for job in context.job_queue.get_jobs_by_name(f"auto_{chat_id}"):
        job.schedule_removal()
    settings = get_user(chat_id)
    for t in settings["times"]:
        context.job_queue.run_daily(auto_job, time=t, chat_id=chat_id, name=f"auto_{chat_id}")

async def auto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    schedule_auto_jobs(context, chat_id)
    settings = get_user(chat_id)
    times_str = ", ".join([t.strftime("%I:%M %p") for t in settings["times"]])
    await update.message.reply_text(f"✅ Auto ON.\nTimes: {times_str} WAT")

async def settime(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not context.args:
        await update.message.reply_text("Usage: /settime 5am 11am 5pm 11pm\nOr: /settime 8:00 14:00 20:00")
        return
    new_times = []
    for arg in context.args:
        t = parse_time_str(arg)
        if t:
            new_times.append(t)
    if not new_times:
        await update.message.reply_text("I didn't understand those times. Try: /settime 8am 2pm 9pm")
        return
    get_user(chat_id)["times"] = new_times
    schedule_auto_jobs(context, chat_id)
    times_str = ", ".join([t.strftime("%I:%M %p") for t in new_times])
    await update.message.reply_text(f"✅ Times updated!\nI will now send you price at: {times_str} WAT")

async def mytimes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    settings = get_user(update.effective_chat.id)
    times_str = ", ".join([t.strftime("%I:%M %p") for t in settings["times"]])
    alert_status = f"ON - {settings['alert_pct']}%" if settings["alert_on"] else "OFF"
    await update.message.reply_text(f"Your auto times:\n{times_str} WAT\n\nAlert: {alert_status}")

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    for job in context.job_queue.get_jobs_by_name(f"auto_{chat_id}"):
        job.schedule_removal()
    await update.message.reply_text("❌ Auto updates OFF.")

# --- REAL-TIME + ALERTS ---
async def check_price_job(context: ContextTypes.DEFAULT_TYPE):
    chat_id = context.job.chat_id
    settings = get_user(chat_id)
    buy, sell = get_both_prices()
    if not buy:
        return

    # LIVE: Send price every time this job runs
    if context.job.name.startswith("live_"):
        msg = "🔴 *LIVE*\n\n" + format_msg(buy, sell, "Bybit P2P Live")
        await context.bot.send_message(chat_id=chat_id, text=msg, parse_mode="Markdown")

    # ALERT: Check % move from last price
    if settings["alert_on"]:
        last = settings["last_price"]
        if last:
            change_pct = abs(buy - last) / last * 100
            if change_pct >= settings["alert_pct"]:
                direction = "📈 UP" if buy > last else "📉 DOWN"
                msg = (
                    f"🚨 *PRICE ALERT! {direction}*\n\n"
                    f"Price moved {change_pct:.2f}%!\n"
                    f"Old: ₦{last:,.2f}\n"
                    f"New Buy: ₦{buy:,.2f}\n"
                    f"New Sell: ₦{sell:,.2f}\n\n"
                    f"Threshold: {settings['alert_pct']}%"
                )
                await context.bot.send_message(chat_id=chat_id, text=msg, parse_mode="Markdown")
                settings["last_price"] = buy
                return
        settings["last_price"] = buy

async def live(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    for job in context.job_queue.get_jobs_by_name(f"live_{chat_id}"):
        job.schedule_removal()
    context.job_queue.run_repeating(check_price_job, interval=120, first=5, chat_id=chat_id, name=f"live_{chat_id}")
    await update.message.reply_text("🔴 LIVE ON. I will send price every 2 minutes.\nSend /stoplive to stop.")

async def stoplive(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    for job in context.job_queue.get_jobs_by_name(f"live_{chat_id}"):
        job.schedule_removal()
    await update.message.reply_text("⏹️ LIVE OFF.")

async def alert(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    settings = get_user(chat_id)
    if not context.args:
        await update.message.reply_text("Usage: /alert 5  (for 5%)\n/alert 10 (for 10%)\n/alert off")
        return
    arg = context.args[0].lower()
    if arg == "off":
        settings["alert_on"] = False
        for job in context.job_queue.get_jobs_by_name(f"alert_{chat_id}"):
            job.schedule_removal()
        await update.message.reply_text("🔕 Alerts OFF.")
        return
    try:
        pct = float(arg)
        if not (1 <= pct <= 20):
            await update.message.reply_text("Please choose between 1% and 20%. Example: /alert 5")
            return
    except ValueError:
        await update.message.reply_text("Use a number. Example: /alert 5")
        return
    settings["alert_pct"] = pct
    settings["alert_on"] = True
    buy, _ = get_both_prices()
    settings["last_price"] = buy
    if not context.job_queue.get_jobs_by_name(f"alert_{chat_id}"):
        context.job_queue.run_repeating(check_price_job, interval=300, first=10, chat_id=chat_id, name=f"alert_{chat_id}")
    await update.message.reply_text(
        f"🚨 Alert ON!\nI will alert you if price moves {pct}% from ₦{buy:,.2f}\n\nI check every 5 minutes in the background."
    )

if __name__ == "__main__":
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("price", price))
    app.add_handler(CommandHandler("auto", auto))
    app.add_handler(CommandHandler("settime", settime))
    app.add_handler(CommandHandler("mytimes", mytimes))
    app.add_handler(CommandHandler("stop", stop))
    app.add_handler(CommandHandler("live", live))
    app.add_handler(CommandHandler("stoplive", stoplive))
    app.add_handler(CommandHandler("alert", alert))
    print("Bot is running...")
    app.run_polling()