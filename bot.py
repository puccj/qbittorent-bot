from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    ContextTypes,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
)
import qbittorrentapi
import logging
import requests
import asyncio
import os
import json

from config import *

# ==== CONNECT TO QBITTORRENT ====
qbt_client = qbittorrentapi.Client(
    host=f"http://{QBITTORRENT_HOST}:{QBITTORRENT_PORT}",
    username=QBITTORRENT_USER,
    password=QBITTORRENT_PASS,
)

# ==== Auth Decorator ====
def restricted(func):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        if user_id not in AUTHORIZED_USERS_ID:
            await update.message.reply_text("🚫 You are not authorized to use this bot.")
            logging.warning(f"Unauthorized access attempt by {user_id}")
            return
        return await func(update, context)
    return wrapper

def admin_only(func):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        if user_id not in AUTHORIZED_USERS_ID[:NUM_ADMINS]:  # Assuming the first NUM_ADMINS IDs are admins
            await update.message.reply_text("🚫 This command is for admin only.")
            for admin in AUTHORIZED_USERS_ID[:NUM_ADMINS]:  # Notify all admins about the unauthorized attempt
                await context.bot.send_message(admin, f"⚠️ Unauthorized admin command attempt by {user_id}")
            return
        return await func(update, context)
    return wrapper

# ==== Command: Start ====
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    welcome_text = (
        "👋 *Welcome to Torrent Raspberry Bot!*\n\n"
        "I am a *private* bot that helps to manage torrents on a Raspberry Pi.\n"
        "_Private_ means that only authorized users can interact with me, so if you are "
        "here by chance I'm sorry but I can't work for you 😅. "
        "However, feel free to copy the code from the [GitHub repository](https://github.com/puccj/qbittorrent-bot) "
        "and develop your own bot!\n\n"
        "For the authorized users, here’s what I can do for you:\n"
        "• Just paste a magnet or an xtravel link and I’ll start downloading it!\n"
        "• /ip — Show the public IP\n"
        "• /status — Show the last 5 torrents and their progress\n\n"
        "To automatically search for torrents, I can suggest you to use "
        "[1337x search bot](https://t.me/search_content_bot) and then forward (or copy-paste) the link to me.\n\n"
        "_Ready when you are!_ 🚀"
    )
    await update.message.reply_text(welcome_text, parse_mode="Markdown")


# ==== Command: Get Public IP ====
@restricted
async def get_ip(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ip = requests.get("https://api.ipify.org").text
    await update.message.reply_text(f"🌐 Raspberry's public IP: {ip}")

# ==== Command: Get status ====
@restricted
async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        torrents = qbt_client.torrents_info(sort="added_on", reverse=True)
        if not torrents:
            await update.message.reply_text("No torrents currently in the list.")
            return

        # get the last 5 added torrents
        latest = torrents[:5]
        msg = "📊 *Last 5 Torrents:*\n\n"
        for t in latest:
            emoji = "🎬" if t.save_path.startswith(DOWNLOAD_PATHS["film"]) else "📺"
            progress = round(t.progress * 100, 1)
            done = "✅" if progress == 100 else "⏳"
            msg += f"{emoji} *{t.name}*\nProgress: {progress}% {done} | State: {t.state}\n\n"

        await update.message.reply_text(msg, parse_mode="Markdown")

    except Exception as e:
        import traceback
        logging.exception("Status command failed")
        await update.message.reply_text(f"⚠️ Error getting status:\n{type(e).__name__}: {e!r}")

# ==== Command: Add torrent (handled via message) ====
@restricted
async def add_torrent(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    if text.startswith("magnet:?") or text.startswith("https://xtravel."):
        context.user_data["magnet"] = text
        await update.message.reply_text("🔗 Magnet link saved. Please select a category.")
    else:
        await update.message.reply_text("Please send a valid magnet link or an xtravel URL.")

# ==== Command: Resume torrent ====
@admin_only
async def resume_torrent(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        return await update.message.reply_text("Usage: /resume <part_of_torrent_name>")

    query = " ".join(context.args).lower()
    matches = [t for t in qbt_client.torrents_info() if query in t.name.lower()]

    if not matches:
        return await update.message.reply_text("No matching torrent found.")
    
    if len(matches) > 1:
        text = "Multiple torrents found:\n" + "\n".join(f"- {t.name}" for t in matches)
        return await update.message.reply_text(text)
    
    t = matches[0]
    try:
        qbt_client.torrents_resume(torrent_hashes=t.hash)
        await update.message.reply_text(f"✅ Resumed: {t.name}", parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"⚠️ Error resuming torrent:\n`{e}`", parse_mode="Markdown")

# ==== Command: Pause torrent ====
@admin_only
async def pause_torrent(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        return await update.message.reply_text("Usage: /pause <part_of_torrent_name>")

    query = " ".join(context.args).lower()
    matches = [t for t in qbt_client.torrents_info() if query in t.name.lower()]

    if not matches:
        return await update.message.reply_text("No matching torrent found.")
    
    if len(matches) > 1:
        text = "Multiple torrents found:\n" + "\n".join(f"- {t.name}" for t in matches)
        return await update.message.reply_text(text)
    
    t = matches[0]
    try:
        qbt_client.torrents_pause(torrent_hashes=t.hash)
        await update.message.reply_text(f"⏸️ Paused: {t.name}", parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"⚠️ Error pausing torrent:\n`{e}`", parse_mode="Markdown")

# ==== Command: Delete torrent ====
@admin_only
async def delete_torrent(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        return await update.message.reply_text("Usage: /delete <part_of_torrent_name>")

    query = " ".join(context.args).lower()
    matches = [t for t in qbt_client.torrents_info() if query in t.name.lower()]

    if not matches:
        return await update.message.reply_text("No matching torrent found.")
    
    if len(matches) > 1:
        text = "Multiple torrents found:\n" + "\n".join(f"- {t.name}" for t in matches)
        return await update.message.reply_text(text)
    
    t = matches[0]
    try:
        qbt_client.torrents_delete(torrent_hashes=t.hash, delete_files=True)
        await update.message.reply_text(f"🗑️ Deleted: {t.name}", parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"⚠️ Error deleting torrent:\n`{e}`", parse_mode="Markdown")

# ==== Message Handler ====
@restricted
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()

    if text.startswith("magnet:?") or text.startswith("https://xtravel."):
        # Save magnet link in user_data for later button callback
        context.user_data["magnet"] = text

        # Create inline keyboard with two buttons
        keyboard = [
            [
                InlineKeyboardButton("🎬 Film", callback_data="film"),
                InlineKeyboardButton("📺 TV Series", callback_data="tv"),
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)

        await update.message.reply_text(
            "Select the category for this torrent:",
            reply_markup=reply_markup,
        )
    else:
        await update.message.reply_text("Send me a magnet link (starting with `magnet:?`) or an xtravel URL.")


# ==== Button Handler ====
@restricted
async def button_click(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    magnet = context.user_data.get("magnet")
    if not magnet:
        await query.edit_message_text("⚠️ No magnet link found in memory. Send a new one.")
        return

    category = query.data
    save_path = DOWNLOAD_PATHS.get(category)

    try:
        qbt_client.torrents_add(urls=magnet, save_path=save_path)
        await query.edit_message_text(
            f"✅ Torrent added to qBittorrent under *{category}* folder!\n"
            f"`{save_path}`",
            parse_mode="Markdown",
        )
    except Exception as e:
        await query.edit_message_text(f"⚠️ Error adding torrent: {e}")

# ==== Disk Space Guard ====
async def get_free_space_mb(path="/"):
    """Return free space in MB."""
    stat = os.statvfs(path)
    return (stat.f_bavail * stat.f_frsize) // (1024 * 1024)

PAUSED_FILE = "paused_torrents.json"

def load_paused_torrents():
    if not os.path.exists(PAUSED_FILE):
        return set()
    with open(PAUSED_FILE, "r") as f:
        return set(json.load(f))

def save_paused_torrents(s):
    with open(PAUSED_FILE, "w") as f:
        json.dump(list(s), f)

async def pause_active_downloads(paused_torrents):
    """Pause only torrents that are actively downloading."""
    torrents = qbt_client.torrents_info()
    changed = False
    for t in torrents:
        if t.state in ("downloading", "stalledDL", "metaDL") and t.hash not in paused_torrents:
            t.pause()
            paused_torrents.add(t.hash)
            changed = True
    if changed:
        save_paused_torrents(paused_torrents)

async def resume_paused_downloads(paused_torrents):
    """Resume torrents that were paused by the disk guard."""
    for torrent_hash in list(paused_torrents):
        try:
            t = qbt_client.torrents_info(torrent_hashes=torrent_hash)[0]
            t.resume()
            paused_torrents.remove(torrent_hash)
            save_paused_torrents(paused_torrents)
        except IndexError:
            # Torrent might have been deleted or completed
            paused_torrents.remove(torrent_hash)
            save_paused_torrents(paused_torrents)
        except Exception as e:
            logging.error(f"Error resuming torrent {torrent_hash}: {e}")

disk_guard_task = None
async def disk_guard(app):
    """Runs forever in the background, without blocking the bot."""
    warned_low = False
    paused_torrents = load_paused_torrents()

    while True:
        try:
            free_mb = await get_free_space_mb("/")

            if free_mb < MIN_FREE_MB:
                if not warned_low:
                    text = f"⚠️ *Low disk space!* Only *{free_mb} MB* left.\nPausing active downloads."
                    for admin in AUTHORIZED_USERS_ID[:NUM_ADMINS]:  # Notify all admins
                        await app.bot.send_message(admin, text, parse_mode="Markdown")
                    warned_low = True

                await pause_active_downloads(paused_torrents)

            elif free_mb >= MIN_FREE_MB + 500:  # add hysteresis to avoid flapping
                if paused_torrents:
                    text = f"✅ *Disk space OK!* Resuming paused downloads.\nFree space: *{free_mb} MB*."
                    for admin in AUTHORIZED_USERS_ID[:NUM_ADMINS]:  # Notify all admins
                        await app.bot.send_message(admin, text, parse_mode="Markdown")
                    await resume_paused_downloads(paused_torrents)

                warned_low = False  # reset warning flag when space is OK again

        except Exception as e:
            logging.error(f"Disk guard error: {e}")

        await asyncio.sleep(30)

async def on_startup(app):
    paused_torrents = load_paused_torrents()
    if paused_torrents:
        logging.info(f"Resuming {len(paused_torrents)} torrents that were paused by disk guard.")
        await resume_paused_downloads(paused_torrents)

    # Start the disk guard task in background
    global disk_guard_task
    disk_guard_task = asyncio.create_task(disk_guard(app))

async def on_shutdown(app):
    global disk_guard_task

    if disk_guard_task:
        disk_guard_task.cancel()
        try:
            await disk_guard_task
        except asyncio.CancelledError:
            logging.info("Disk guard task has been cancelled successfully.")

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, filename="bot.log", filemode="a", format="%(asctime)s - %(levelname)s - %(message)s")

    if FILTER_LOGS:
        for name in ("httpx", "httpcore", "urllib3"):
            logging.getLogger(name).addFilter(lambda record: "getUpdates" not in record.getMessage())

    app = ApplicationBuilder().token(BOT_TOKEN).post_init(on_startup).post_shutdown(on_shutdown).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("ip", get_ip))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("addtorrent", add_torrent))
    app.add_handler(CommandHandler("resume", resume_torrent))
    app.add_handler(CommandHandler("pause", pause_torrent))
    app.add_handler(CommandHandler("delete", delete_torrent))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(CallbackQueryHandler(button_click))

    logging.info("🤖 Bot is running... Press Ctrl+C to stop.")
    app.run_polling()
