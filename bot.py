import os
import sys
import subprocess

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

def buscar_codigo_yopmail(correo):
    try:
        partes = correo.split("@")
        if len(partes) != 2:
            return None
        user_name = partes[0].strip()
        
        session = requests.Session()
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
        })
        
        # Consultar la versión móvil/HTML ligera de YOPmail
        url_box = f"https://html.yopmail.com/box.php?login={user_name}"
        response = session.get(url_box)
        
        if response.status_code != 200:
            return None

        soup = BeautifulSoup(response.text, "html.parser")
        
        # Buscar los enlaces de los correos dentro de la bandeja ligera
        links = soup.find_all("a", href=True)
        mail_links = [link['href'] for link in links if "mail.php?id=" in link['href']]
        
        if mail_links:
            # Tomar el correo más reciente (el primero de la lista)
            latest_mail_link = mail_links[0]
            if not latest_mail_link.startswith("http"):
                latest_mail_link = f"https://html.yopmail.com/{latest_mail_link}"
            
            # Entrar al contenido del correo de Disney
            mail_response = session.get(latest_mail_link)
            mail_soup = BeautifulSoup(mail_response.text, "html.parser")
            
            # Extraer todo el texto del correo
            texto_correo = mail_soup.get_text()
            
            # Buscar un código de 4 a 6 dígitos en el mensaje
            match = re.search(r"\b(\d{4,6})\b", texto_correo)
            if match:
                return match.group(1)

        # Respaldo: Buscar directamente en todo el texto de la bandeja si el enlace directo falla
        texto_bandeja = soup.get_text()
        match_general = re.search(r"\b(\d{4,6})\b", texto_bandeja)
        if match_general:
            return match_general.group(1)

        return None
    except Exception as e:
        logger.error(f"Error leyendo el contenido de YOPmail: {e}")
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
        await query.message.edit_text("📧 Envía tu correo de YOPmail (ej: `tucorreo@yopmail.com`):", parse_mode="Markdown")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_state.get(user_id) == "esperando_correo":
        correo = update.message.text.strip()
        
        if "@yopmail" not in correo.lower():
            await update.message.reply_text("❌ Por favor, usa un correo de YOPmail.")
            return

        await update.message.reply_text("⏳ Leyendo el correo de Disney...")
        
        codigo = buscar_codigo_yopmail(correo)
        if codigo:
            user_credits[user_id] = user_credits.get(user_id, CREDITOS_INICIALES) - 1
            user_state.pop(user_id, None)
            await update.message.reply_text(f"✅ **¡Código encontrado!**\n\nCódigo: **{codigo}**", parse_mode="Markdown")
        else:
            await update.message.reply_text("❌ No pude extraer el código del mensaje. Vuelve a intentarlo en un momento.")
            user_state.pop(user_id, None)

if __name__ == "__main__":
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message))
    app.run_polling()
