import os
import sys
import subprocess
import time

# Auto-instalar dependencias de forma robusta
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

def extraer_codigo_de_texto(texto):
    if not texto:
        return None
    # Busca patrones comunes de códigos de verificación de Disney (4 a 6 dígitos)
    matches = re.findall(r"\b(\d{4,6})\b", texto)
    for m in matches:
        # Filtramos para evitar capturar años o números largos de teléfono si los hubiera
        if len(m) in [4, 5, 6]:
            return m
    return None

def buscar_codigo_yopmail_robusto(correo):
    """
    Intenta buscar el código haciendo múltiples reintentos automáticos 
    durante 15 segundos para darle tiempo a Disney de enviar el correo.
    """
    partes = correo.split("@")
    if len(partes) != 2:
        return None
    user_name = partes[0].strip()

    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15",
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest"
    })

    # Hacemos hasta 5 intentos con pausas de 3 segundos (15 segundos en total de espera inteligente)
    for intento in range(5):
        try:
            # URL de la bandeja ligera / API interna de YOPmail
            url_box = f"https://html.yopmail.com/box.php?login={user_name}"
            response = session.get(url_box, timeout=10)
            
            if response.status_code == 200:
                soup = BeautifulSoup(response.text, "html.parser")
                
                # Buscar todos los enlaces de correos en la bandeja
                links = soup.find_all("a", href=True)
                mail_links = [l['href'] for l in links if "mail.php?id=" in l['href']]
                
                if mail_links:
                    # Revisar los primeros 3 correos más recientes por si acaso
                    for link in mail_links[:3]:
                        if not link.startswith("http"):
                            link = f"https://html.yopmail.com/{link}"
                        
                        mail_res = session.get(link, timeout=10)
                        if mail_res.status_code == 200:
                            mail_soup = BeautifulSoup(mail_res.text, "html.parser")
                            cuerpo_texto = mail_soup.get_text()
                            
                            codigo = extraer_codigo_de_texto(cuerpo_texto)
                            if codigo:
                                return codigo

                # Respaldo rápido en el texto general de la bandeja
                codigo_general = extraer_codigo_de_texto(soup.get_text())
                if codigo_general:
                    return codigo_general

        except Exception as e:
            logger.error(f"Error en intento {intento}: {e}")
        
        # Esperar 3 segundos antes del siguiente reintento automático
        if intento < 4:
            time.sleep(3)
            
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
    elif query.data == "pedir_codigo":
        if user_credits.get(user_id, CREDITOS_INICIALES) <= 0:
            await query.message.edit_text("❌ No tienes créditos suficientes.")
            return
        user_state[user_id] = "esperando_correo"
        await query.message.edit_text("📧 Envía tu correo completo de YOPmail (ej: `tucorreo@yopmail.com`):", parse_mode="Markdown")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_state.get(user_id) == "esperando_correo":
        correo = update.message.text.strip()
        
        if "@yopmail" not in correo.lower():
            await update.message.reply_text("❌ Por favor, escribe un correo válido de YOPmail.")
            return

        mensaje_espera = await update.message.reply_text("⏳ Buscando código automáticamente (esto puede tardar unos segundos)...")
        
        # Ejecutar la búsqueda con reintentos
        codigo = buscar_codigo_yopmail_robusto(correo)
        
        if codigo:
            user_credits[user_id] = user_credits.get(user_id, CREDITOS_INICIALES) - 1
            user_state.pop(user_id, None)
            await mensaje_espera.edit_text(
                f"✅ **¡Código encontrado con éxito!**\n\n"
                f"Correo: `{correo}`\n"
                f"Código: **{codigo}**\n\n"
                f"Te quedan **{user_credits[user_id]} créditos**.",
                parse_mode="Markdown"
            )
        else:
            await mensaje_espera.edit_text(
                "❌ No se encontró el código después de varios intentos.\n"
                "Asegúrate de haberle dado clic a enviar código en Disney+ antes de mandar tu correo aquí."
            )
            user_state.pop(user_id, None)

if __name__ == "__main__":
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), handle_message))
    app.run_polling()
