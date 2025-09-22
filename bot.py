import logging
import aiosqlite
from datetime import datetime
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup
)
from telegram.ext import (
    ApplicationBuilder, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes, ConversationHandler
)

logging.basicConfig(level=logging.INFO)

# ----- Conversation states -----
MAIN_MENU, CREATE_NAME, CREATE_INSTRUCTIONS, MY_BOTS, BOT_ACTIONS = range(5)

DB_PATH = "bots.db"

# ========== DB HELPERS ==========

async def init_db():
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
        CREATE TABLE IF NOT EXISTS user_bots (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            bot_name TEXT NOT NULL,
            instructions TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """)
        await db.commit()

async def add_bot(user_id: int, bot_name: str, instructions: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO user_bots (user_id, bot_name, instructions, created_at) VALUES (?,?,?,?)",
            (user_id, bot_name, instructions, datetime.utcnow().isoformat())
        )
        await db.commit()

async def list_bots(user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        async with db.execute(
            "SELECT id, bot_name FROM user_bots WHERE user_id = ?", (user_id,)
        ) as cur:
            return await cur.fetchall()

async def delete_bot(bot_id: int, user_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "DELETE FROM user_bots WHERE id = ? AND user_id = ?",
            (bot_id, user_id)
        )
        await db.commit()

# ========== HANDLERS ==========

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    return await show_main_menu(update, context)

async def show_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("Create New Bot", callback_data="create")],
        [InlineKeyboardButton("My Bots", callback_data="mybots")]
    ]
    markup = InlineKeyboardMarkup(keyboard)

    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text("Main Menu:", reply_markup=markup)
    else:
        await update.message.reply_text("Main Menu:", reply_markup=markup)
    return MAIN_MENU

# ----- Create Bot Flow -----
async def main_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "create":
        await query.edit_message_text("Enter a name for your new bot:")
        return CREATE_NAME
    elif query.data == "mybots":
        bots = await list_bots(query.from_user.id)
        if not bots:
            await query.edit_message_text("You have no bots yet.", reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("Main Menu", callback_data="back_main")]]
            ))
            return MAIN_MENU
        buttons = [
            [InlineKeyboardButton(b[1], callback_data=f"bot_{b[0]}")] for b in bots
        ]
        buttons.append([InlineKeyboardButton("Main Menu", callback_data="back_main")])
        await query.edit_message_text("Your Bots:", reply_markup=InlineKeyboardMarkup(buttons))
        return MY_BOTS
    elif query.data == "back_main":
        return await show_main_menu(update, context)

async def get_bot_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["new_bot_name"] = update.message.text
    await update.message.reply_text("Great! Now send the custom instructions for this bot:")
    return CREATE_INSTRUCTIONS

async def get_bot_instructions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = context.user_data.pop("new_bot_name")
    instructions = update.message.text
    await add_bot(update.effective_user.id, name, instructions)

    # After creation show action buttons
    keyboard = [
        [InlineKeyboardButton("Add /tts command", callback_data="add_tts")],
        [InlineKeyboardButton("Add /image command", callback_data="add_image")],
        [InlineKeyboardButton("Main Menu", callback_data="back_main")]
    ]
    await update.message.reply_text(
        f"✅ Your bot **{name}** is now alive!\nYou can add extra commands:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return MAIN_MENU  # we’re effectively back at menu-level actions

# ----- My Bots Actions -----
async def mybots_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data.startswith("bot_"):
        bot_id = int(query.data.split("_")[1])
        context.user_data["selected_bot"] = bot_id
        buttons = [
            [InlineKeyboardButton("Delete Bot", callback_data="del_bot")],
            [InlineKeyboardButton("Change Instructions", callback_data="chg_instr")],
            [InlineKeyboardButton("Main Menu", callback_data="back_main")]
        ]
        await query.edit_message_text(
            f"Bot ID {bot_id} selected.",
            reply_markup=InlineKeyboardMarkup(buttons)
        )
        return BOT_ACTIONS
    elif query.data == "back_main":
        return await show_main_menu(update, context)

async def bot_actions_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    bot_id = context.user_data.get("selected_bot")
    if query.data == "del_bot" and bot_id:
        await delete_bot(bot_id, query.from_user.id)
        await query.edit_message_text("Bot deleted.")
        return await show_main_menu(update, context)
    elif query.data == "chg_instr":
        await query.edit_message_text("Feature not implemented yet.")
        return BOT_ACTIONS
    elif query.data == "back_main":
        return await show_main_menu(update, context)

# ========== MAIN APP ==========
async def main():
    await init_db()
    app = ApplicationBuilder().token("YOUR_BOT_TOKEN").build()

    conv = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            MAIN_MENU: [CallbackQueryHandler(main_menu_callback)],
            CREATE_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_bot_name)],
            CREATE_INSTRUCTIONS: [MessageHandler(filters.TEXT & ~filters.COMMAND, get_bot_instructions)],
            MY_BOTS: [CallbackQueryHandler(mybots_callback)],
            BOT_ACTIONS: [CallbackQueryHandler(bot_actions_callback)],
        },
        fallbacks=[CommandHandler("start", start)],
    )

    app.add_handler(conv)
    await app.run_polling()

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
