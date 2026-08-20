import os
import logging
import re
import requests
from bs4 import BeautifulSoup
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

def buscar_codigo_yopmail(correo):
    try:
        # Extraer el nombre de usuario de YOPmail (ej: usuario de usuario@yopmail.com)
        user_yop = correo.split("@")[0].strip()
        
        # Consultar la bandeja de YOPmail
        url_inbox = f"https://yopmail.com/en/inbox?login={user_yop}"
        headers = {"User-Agent": "Mozilla/5.0"}
        response = requests.get(url_inbox, headers=headers)
        
        if response.status_code != 200:
            return None

        soup = BeautifulSoup(response.text, "html.parser")
        
        # Buscar los mensajes en la bandeja
        mails = soup.find_all("div", class_="m")
        for mail in mails:
            texto_mail = mail.get_text()
            # Buscar códigos típicos de verificación de 6 o 4 dígitos o patrones de Disney
            match = re.search(r"\b(\d{4,6})\b", texto_mail)
            if match:
                return match.group(1)
        
        return None
    except Exception as e:
        logger.error(f"Error leyendo YOPmail: {e}")
        return None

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
            await query.message.edit_text("❌ No tienes créditos suficientes.")
            return
        user_state[user_id] = "esperando_correo"
        await query.message.edit_text("📧 Envía el correo de YOPmail (ejemplo: `tu-correo@yopmail.com`):", parse_mode="Markdown")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_state.get(user_id) == "esperando_correo":
        correo_usuario = update.message.text.strip()
        
        if "@yopmail" not in correo_usuario:
            await update.message.reply_text("❌ Por favor, envía un correo válido de YOPmail.")
            return

        await update.message.reply_text("⏳ Buscando código en YOPmail, espera un momento...")
        
        # Intentar buscar el código
        codigo = buscar_codigo_yopmail(correo_usuario)
        
        if codigo:
            user_credits[user_id] = user_credits.get(user_id, CREDITOS_INICIALES) - 1
            user_state.pop(user_id, None)
            await update.message.reply_text(
                f"✅ **¡Código encontrado!**\n\n"
                f"Correo: `{correo_usuario}`\n"
                f"Código: **{codigo}**\n\n"
                f"Te quedan **{user_credits[user_id]} créditos**.",
                parse_mode="Markdown"
            )
        else:
            await update.message.reply_text(
                "❌ No se encontró ningún código reciente en ese YOPmail.\n"
                "Asegúrate de haber solicitado el código en Disney antes de enviarlo aquí e inténtalo de nuevo."
            )
            user_state.pop(user_id, None)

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
