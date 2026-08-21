import os
import sys
import subprocess
import time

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

def buscar_codigo_libre(correo):
    """
    Busca códigos en cualquier correo que el usuario proporcione, 
    intentando consultar la bandeja ligera si es YOPmail o haciendo scraping general.
    """
    try:
        partes = correo.split("@")
        if len(partes) != 2:
            return None
        
        user_name = partes[0].strip()
        domain = partes[1].strip().lower()

        session = requests.Session()
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })

        # Si es YOPmail o usa dominios soportados por su red ligera
        if "yopmail" in domain or "fr.nf" in domain or "emalupe" in domain:
            # Intentar consultar vía la interfaz HTML ligera de YOPmail/dominios alternativos
            url_box = f"https://html.yopmail.com/box.php?login={user_name}"
            response = session.get(url_box, timeout=10)
            
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, "html.parser")
                
                # Buscar enlaces de correos
                links = soup.find_all("a", href=True)
                mail_links = [l['href'] for l in links if "mail.php?id=" in l['href']]
                
                for link in mail_links[:3]:
                    if not link.startswith("http"):
                        link = f"https://html.yopmail.com/{link}"
                    
                    mail_res = session.get(link, timeout=10)
                    if mail_res.status_code == 200:
                        mail_soup = BeautifulSoup(mail_res.text, "html.parser")
                        texto = mail_soup.get_text()
                        
                        match = re.search(r"\b(\d{4,6})\b", texto)
                        if match:
                            return match.group(1)

                # Respaldo en texto general de la bandeja
                texto_general = soup.get_text()
                match_gen = re.search(r"\b(\d{4,6})\b", texto_general)
                if match_gen:
                    return match_gen.group(1)

        return None
    except Exception as e:
        logger.error(f"Error buscando en correo libre: {e}")
        return None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in user_credits:
        user_credits[user_id] = CREDITOS_INICIALES

    keyboard = [
        [InlineKeyboardButton("🎟️ Ingresar Correo y Buscar", callback_data="pedir_correo")],
        [InlineKeyboardButton("💎 Mis Créditos", callback_data="ver_creditos")],
    ]
    await update.message.reply_text(
        f"¡Hola! Tienes **{user_credits[user_id]} créditos** disponibles.",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    if query.data == "ver_creditos":
        saldo = user_credits.get(user_id, CREDITOS_INICIALES)
        await query.message.edit_text(f"💎 **Tu saldo actual:** {saldo} créditos.", parse_mode="Markdown")
    elif query.data == "pedir_correo":
        if user_credits.get(user_id, CREDITOS_INICIALES) <= 0:
            await query.message.edit_text("❌ No tienes créditos suficientes.")
            return
        user_state[user_id] = "esperando_correo_libre"
        await query.message.edit_text("📧 **Envía el correo completo** que quieras revisar (ej: `tucorreo@dominio.com`):", parse_mode="Markdown")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_state.get(user_id) == "esperando_correo_libre":
        correo = update.message.text.strip()
        
        if "@" not in correo:
            await update.message.reply_text("❌ Envía un correo válido que contenga '@'.")
            return

        msg_espera = await update.message.reply_text(f"⏳ Buscando códigos en `{correo}`...", parse_mode="Markdown")
        
        # Intentar buscar con reintentos inteligentes
        codigo = None
        for _ in range(3):
            codigo = buscar_codigo_libre(correo)
            if codigo:
                break
            time.sleep(3)
        
        if codigo:
            user_credits[user_id] = user_credits.get(user_id, CREDITOS_INICIALES) - 1
            user_state.pop(user_id, None)
            await msg_espera.edit_text(
                f"✅ **¡Código encontrado!**\n\n"
                f"Correo: `{correo}`\n"
                f"Código: **{codigo}**\n\n"
                f"Te quedan **{user_credits[user_id]} créditos**.",
                parse_mode="Markdown"
            )
        else:
            await msg_espera.edit_text(
                f"❌ No se encontró ningún código en `{correo}`.\n"
                "Asegúrate de haberle dado clic en enviar código en la plataforma antes de mandarlo aquí.",
                parse_mode="Markdown"
            )
            user_state.pop(user_id, None)

if __name__ == "__main__":
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message))
    app.run_polling()
