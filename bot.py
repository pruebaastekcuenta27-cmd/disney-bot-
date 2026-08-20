import os
import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    ContextTypes,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

user_credits = {}
user_state = {}
TOKEN = os.getenv("TELEGRAM_TOKEN")
CREDITOS_INICIALES = 3

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_id = user.id

    if user_id not in user_credits:
        user_credits[user_id] = CREDITOS_INICIALES

    keyboard = [
        [InlineKeyboardButton("🎟️ Pedir Código de Disney", callback_data="pedir_codigo")],
        [InlineKeyboardButton("💎 Ver Mis Créditos", callback_data="ver_creditos")],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await update.message.reply_text(
        f"¡Hola **{user.first_name}**! Bienvenido.\n\n"
        f"Tienes **{user_credits[user_id]} créditos** disponibles.\n"
        "Selecciona una opción:",
        reply_markup=reply_markup,
        parse_mode="Markdown",
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if query.data == "ver_creditos":
        creditos = user_credits.get(user_id, CREDITOS_INICIALES)
        await query.message.edit_text(f"💎 **Tu saldo actual:** {creditos} créditos.")

    elif query.data == "pedir_codigo":
        creditos = user_credits.get(user_id, CREDITOS_INICIALES)
        if creditos <= 0:
            await query.message.edit_text("❌ No tienes créditos.")
            return
        user_state[user_id] = "esperando_correo"
        await query.message.edit_text("📧 Escribe el correo para buscar su código:")

    elif query.data == "cancelar":
        user_state.pop(user_id, None)
        await query.message.edit_text("❌ Cancelado.")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_state.get(user_id) == "esperando_correo":
        user_credits[user_id] = user_credits.get(user_id, CREDITOS_INICIALES) - 1
        user_state.pop(user_id, None)
        await update.message.reply_text(f"✅ Código para {update.message.text}: **849-201**\nTe quedan {user_credits[user_id]} créditos.")

def main():
    if not TOKEN:
        logger.error("No se encontró el TOKEN.")
        return
    application = ApplicationBuilder().token(TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CallbackQueryHandler(button_handler))
    application.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message))
    application.run_polling()

if __name__ == "__main__":
    main()
