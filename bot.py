import os
import json
import datetime
import requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    JobQueue,
)

# --- Config ---
BOT_TOKEN = os.getenv("BOT_TOKEN")
STATE_FILE = "state.json"

# --- State Helpers ---
def load_state():
    if not os.path.exists(STATE_FILE):
        return {}
    with open(STATE_FILE, "r") as f:
        return json.load(f)

def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)

def get_group_state(chat_id):
    state = load_state()
    return state.get(str(chat_id), {
        "active_contest": None,
        "solved": [],
        "rank1": None,
        "hosts": {},
        "pending_hosts": {}
    })

def update_group_state(chat_id, data):
    state = load_state()
    state[str(chat_id)] = data
    save_state(state)

# --- Check if any host exists ---
def has_hosts(chat_id):
    state = get_group_state(chat_id)
    return bool(state.get("hosts"))

# --- Fetch contests for active hosts (filter by host and keyword) ---
def get_filtered_contests(chat_id):
    url = f"https://vjudge.net/contest/data?page=1&size=50"
    resp = requests.get(url).json()
    contests = []
    state = get_group_state(chat_id)
    hosts = state.get("hosts", {})
    for c in resp["data"]:
        if c["running"]:
            for host, data in hosts.items():
                if c["author"] == host and any(kw.lower() in c["title"].lower() for kw in data["keywords"]):
                    contests.append(c)
    return contests

# --- Command Handlers ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not has_hosts(chat_id):
        await update.message.reply_text(
            "⚠️ No host exists for this group. Admins must add at least one host using /AddNewContestHost."
        )
    else:
        await update.message.reply_text("👋 Bot started! Use /contests to view active contests.")

async def stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    state = get_group_state(chat_id)
    state["active_contest"] = None
    update_group_state(chat_id, state)
    await update.message.reply_text("🛑 Updates stopped.")

async def contests(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not has_hosts(chat_id):
        await update.message.reply_text(
            "⚠️ No host exists. Admins must add at least one host first using /AddNewContestHost."
        )
        return
    contests_list = get_filtered_contests(chat_id)
    if not contests_list:
        await update.message.reply_text("❌ No running contests.")
        return
    msg = "🏆 Running Contests:\n\n"
    for c in contests_list:
        start = datetime.datetime.fromtimestamp(c["begin"]/1000).strftime("%Y-%m-%d %H:%M")
        end = datetime.datetime.fromtimestamp(c["end"]/1000).strftime("%Y-%m-%d %H:%M")
        msg += f"- {c['title']} (🕒 {start} → {end})\n"
    if len(contests_list) > 1:
        msg += "\nUse /ActivateContestUpdate to select a contest."
    await update.message.reply_text(msg)

# --- Activate contest selection ---
async def activate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not has_hosts(chat_id):
        await update.message.reply_text(
            "⚠️ No host exists. Admins must add at least one host first using /AddNewContestHost."
        )
        return
    contests_list = get_filtered_contests(chat_id)
    if not contests_list:
        await update.message.reply_text("❌ No running contests.")
        return
    buttons = [[InlineKeyboardButton(c["title"], callback_data=str(c["id"]))] for c in contests_list]
    keyboard = InlineKeyboardMarkup(buttons)
    await update.message.reply_text("Select a contest:", reply_markup=keyboard)

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    contest_id = query.data
    chat_id = query.message.chat.id
    state = get_group_state(chat_id)
    state["active_contest"] = contest_id
    update_group_state(chat_id, state)
    await query.edit_message_text(text=f"✅ Activated contest {contest_id}")

# --- Rank commands ---
async def rank(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    state = get_group_state(chat_id)
    if not state["active_contest"]:
        await update.message.reply_text("⚠️ Please activate a contest first.")
        return
    url = f"https://vjudge.net/contest/rank/single/{state['active_contest']}"
    resp = requests.get(url).json()
    standings = [f"{i+1}. {row['user']['name']} – {row['score']}" for i, row in enumerate(resp["rankList"][:5])]
    await update.message.reply_text("📊 Current Rank:\n" + "\n".join(standings))

async def topranked(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    state = get_group_state(chat_id)
    if not state["active_contest"]:
        await update.message.reply_text("⚠️ Activate a contest first.")
        return
    url = f"https://vjudge.net/contest/rank/single/{state['active_contest']}"
    resp = requests.get(url).json()
    leader = resp["rankList"][0]["user"]["name"]
    await update.message.reply_text(f"🏆 Current Leader: {leader}")

async def finalrank(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    state = get_group_state(chat_id)
    if not state["active_contest"]:
        await update.message.reply_text("⚠️ Activate a contest first.")
        return
    contests_list = get_filtered_contests(chat_id)
    active_id = state["active_contest"]
    contest_active = any(c["id"] == int(active_id) for c in contests_list)
    if contest_active:
        await update.message.reply_text("⏳ Contest still running. Wait till it ends.")
    else:
        url = f"https://vjudge.net/contest/rank/single/{active_id}"
        resp = requests.get(url).json()
        standings = [f"{i+1}. {row['user']['name']} – {row['score']}" for i, row in enumerate(resp["rankList"])]
        await update.message.reply_text("📊 Final Standings:\n" + "\n".join(standings))

# --- Daily rank job ---
async def daily_rank(context: ContextTypes.DEFAULT_TYPE):
    for chat_id in load_state().keys():
        state = get_group_state(chat_id)
        if not state["active_contest"]:
            continue
        url = f"https://vjudge.net/contest/rank/single/{state['active_contest']}"
        resp = requests.get(url).json()
        standings = [f"{i+1}. {row['user']['name']} – {row['score']}" for i, row in enumerate(resp["rankList"][:5])]
        await context.bot.send_message(chat_id=int(chat_id), text="📊 Daily Standings:\n" + "\n".join(standings))

# --- First Solve & Leader Change Alerts ---
async def check_updates(context: ContextTypes.DEFAULT_TYPE):
    state_all = load_state()
    for chat_id_str, gstate in state_all.items():
        chat_id = int(chat_id_str)
        contest_id = gstate.get("active_contest")
        if not contest_id:
            continue
        try:
            url_sub = f"https://vjudge.net/contest/submission/data/{contest_id}?page=1&size=1000"
            submissions = requests.get(url_sub).json().get("data", [])
            solved_set = set(gstate.get("solved", []))
            for sub in submissions:
                if sub["status"] == "Accepted":
                    problem_id = sub["problem"]["id"]
                    username = sub["user"]["name"]
                    if problem_id not in solved_set:
                        solved_set.add(problem_id)
                        await context.bot.send_message(chat_id=chat_id,
                            text=f"🎉 First Solve! {username} solved problem {sub['problem']['title']}")
            gstate["solved"] = list(solved_set)

            url_rank = f"https://vjudge.net/contest/rank/single/{contest_id}"
            rank_list = requests.get(url_rank).json()["rankList"]
            if not rank_list:
                continue
            current_leader = rank_list[0]["user"]["name"]
            last_leader = gstate.get("rank1")
            if current_leader != last_leader:
                msg = f"🏆 New Leader! {current_leader} is now Rank 1" if last_leader is None else f"🔥 {current_leader} took the lead! Previous leader: {last_leader}"
                gstate["rank1"] = current_leader
                await context.bot.send_message(chat_id=chat_id, text=msg)

            update_group_state(chat_id, gstate)
        except Exception as e:
            print(f"Error in check_updates for chat {chat_id}: {e}")

# --- Host Management ---
async def add_new_contest_host(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_name = update.effective_user.username or str(update.effective_user.id)
    if "step" not in context.user_data:
        await update.message.reply_text("Enter your VJudge username:")
        context.user_data["step"] = "awaiting_username"
        return
    step = context.user_data["step"]
    if step == "awaiting_username":
        context.user_data["vj_username"] = update.message.text.strip()
        context.user_data["step"] = "awaiting_keyword"
        await update.message.reply_text("Enter your contest keyword/phrase:")
    elif step == "awaiting_keyword":
        keyword = update.message.text.strip()
        username = context.user_data["vj_username"]
        state = get_group_state(chat_id)
        state.setdefault("pending_hosts", {})
        state["pending_hosts"][username] = {"keywords": [keyword], "tg_user": user_name}
        update_group_state(chat_id, state)
        context.user_data.clear()
        await update.message.reply_text("✅ Your request has been submitted for admin approval.")

async def see_host_request(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    state = get_group_state(chat_id)
    pending = state.get("pending_hosts", {})
    if not pending:
        await update.message.reply_text("No pending host requests.")
        return
    msg = "📌 Pending Host Requests:\n"
    for u, data in pending.items():
        msg += f"- {u} (Keyword: {', '.join(data['keywords'])}, requested by @{data['tg_user']})\n"
    await update.message.reply_text(msg)

async def approve_host(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    member = await update.effective_chat.get_member(update.effective_user.id)
    if member.status not in ("administrator", "creator"):
        await update.message.reply_text("❌ Only admins can approve hosts.")
        return
    if not context.args:
        await update.message.reply_text("Usage: /ApproveContestHost <VJudgeUsername>")
        return
    username = context.args[0]
    state = get_group_state(chat_id)
    pending = state.get("pending_hosts", {})
    if username not in pending:
        await update.message.reply_text("❌ No such pending request.")
        return
    host_data = pending.pop(username)
    state.setdefault("hosts", {})
    state["hosts"][username] = {"keywords": host_data["keywords"]}
    update_group_state(chat_id, state)
    await update.message.reply_text(f"✅ Approved {username} as contest host.")

async def change_keyword(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    member = await update.effective_chat.get_member(update.effective_user.id)
    if member.status not in ("administrator", "creator"):
        await update.message.reply_text("❌ Only admins can change host keywords.")
        return
    if len(context.args) < 2:
        await update.message.reply_text("Usage: /ChangeKeyword <username> <newKeyword>")
        return
    username, new_keyword = context.args[0], context.args[1]
    state = get_group_state(chat_id)
    if username not in state.get("hosts", {}):
        await update.message.reply_text("❌ Not an approved host.")
        return
    state["hosts"][username]["keywords"] = [new_keyword]
    update_group_state(chat_id, state)
    await update.message.reply_text(f"✅ Updated keyword for {username} → {new_keyword}")

async def remove_host(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    member = await update.effective_chat.get_member(update.effective_user.id)
    if member.status not in ("administrator", "creator"):
        await update.message.reply_text("❌ Only admins can remove hosts.")
        return
    if not context.args:
        await update.message.reply_text("Usage: /RemoveHost <username>")
        return
    username = context.args[0]
    state = get_group_state(chat_id)
    if username in state.get("hosts", {}):
        state["hosts"].pop(username)
        update_group_state(chat_id, state)
        await update.message.reply_text(f"✅ Removed host {username}")
    else:
        await update.message.reply_text("❌ No such host.")

# --- Main ---
def main():
    app = Application.builder().token(BOT_TOKEN).build()

    # Core commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stop", stop))
    app.add_handler(CommandHandler("contests", contests))
    app.add_handler(CommandHandler("ActivateContestUpdate", activate))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(CommandHandler("rank", rank))
    app.add_handler(CommandHandler("TopRanked", topranked))
    app.add_handler(CommandHandler("FinalRank", finalrank))

    # Host management
    app.add_handler(CommandHandler("AddNewContestHost", add_new_contest_host))
    app.add_handler(CommandHandler("SeeHostRequest", see_host_request))
    app.add_handler(CommandHandler("ApproveContestHost", approve_host))
    app.add_handler(CommandHandler("ChangeKeyword", change_keyword))
    app.add_handler(CommandHandler("RemoveHost", remove_host))

    # Jobs
    job_queue: JobQueue = app.job_queue
    job_queue.run_daily(daily_rank, time=datetime.time(hour=9, minute=0))
    job_queue.run_repeating(check_updates, interval=180, first=10)  # every 3 min

    app.run_polling()

if __name__ == "__main__":
    main()
