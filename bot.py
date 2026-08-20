import os
import sys
import subprocess

# Auto-instalar dependencias si no están presentes en Render
try:
    import requests
    from bs4 import BeautifulSoup
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "requests", "beautifulsoup4"])
    import requests
    from bs4 import BeautifulSoup

import logging
import re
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

def buscar_codigo_correo(correo):
    try:
        # Extraer usuario y dominio
        partes = correo.split("@")
        if len(partes) != 2:
            return None
        user_yop = partes[0].strip()
        
        session = requests.Session()
        session.headers.update({"User-Agent": "Mozilla/5.0"})
        
        # YOPmail y sus dominios alternativos comparten el mismo backend de bandejas
        session.get(f"https://yopmail.com/en/inbox?login={user_yop}")
        response = session.get(f"https://yopmail.com/en/maillist?d={user_yop}&p=1")
        
        soup = BeautifulSoup(response.text, "html.parser")
        mails = soup.find_all("div", class_="m")
        
        for mail in mails:
            texto_mail = mail.get_text()
            # Busca códigos de verificación típicos de 4 a 6 dígitos
            match = re.search(r"\b(\d{4,6})\b", texto_mail)
            if match:
                return match.group(1)
        return None
    except Exception as e:
        logger.error(f"Error leyendo la bandeja: {e}")
        return None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in user_credits:
        user_credits[user_id] = CREDITOS_INICIALES

    keyboard = [
        [InlineKeyboardButton("🎟️ Pedir Código", callback_data="pedir_codigo")],
        [InlineKeyboardButton("💎 Mis Créditos", callback_data="ver_creditos")],
    ]
    await update.message.reply_text(
        f"¡Hola! Tienes {user_credits[user_id]} créditos.",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if query.data == "ver_creditos":
        await query.message.edit_text(f"💎 Saldo: {user_credits.get(user_id, CREDITOS_INICIALES)} créditos.")
    elif query.data == "pedir_codigo":
        if user_credits.get(user_id, 0) <= 0:
            await query.message.edit_text("❌ Sin créditos.")
            return
        user_state[user_id] = "esperando_correo"
        await query.message.edit_text("📧 Envía tu correo temporal completo:")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_state.get(user_id) == "esperando_correo":
        correo = update.message.text.strip()
        
        if "@" not in correo:
            await update.message.reply_text("❌ Envía un correo válido con '@'.")
            return

        await update.message.reply_text("⏳ Buscando código...")
        
        codigo = buscar_codigo_correo(correo)
        if codigo:
            user_credits[user_id] = user_credits.get(user_id, CREDITOS_INICIALES) - 1
            user_state.pop(user_id, None)
            await update.message.reply_text(f"✅ ¡Código encontrado!\n\nCódigo: **{codigo}**", parse_mode="Markdown")
        else:
            await update.message.reply_text("❌ No encontré ningún mensaje nuevo en ese buzón. Asegúrate de pedir el código en la plataforma antes de enviarlo aquí.")
            user_state.pop(user_id, None)

if __name__ == "__main__":
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message))
    app.run_polling()
