import os
import sys
import subprocess
import time

# Auto-instalar dependencias
try:
    import requests
except ImportError:
    subprocess.check_call([sys.executable, "-m", "pip", "install", "requests"])
    import requests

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
user_emails = {}  # Guarda el correo y contraseña temporal de cada usuario
TOKEN = os.getenv("TELEGRAM_TOKEN")
CREDITOS_INICIALES = 3

API_BASE = "https://api.mail.tm"

def crear_correo_temporal():
    try:
        # 1. Obtener dominios disponibles
        resp_dom = requests.get(f"{API_BASE}/domains", timeout=10)
        if resp_dom.status_code != 200:
            return None, None
        
        dominios = resp_dom.json()
        if not dominios:
            return None, None
        
        dominio = dominios[0]['domain']
        
        # Generar un nombre de usuario aleatorio
        import random
        import string
        usuario = ''.join(random.choices(string.ascii_lowercase + string.digits, k=10))
        email = f"{usuario}@{dominio}"
        password = "Password123!"
        
        # 2. Crear la cuenta
        resp_crear = requests.post(f"{API_BASE}/accounts", json={
            "address": email,
            "password": password
        }, timeout=10)
        
        if resp_crear.status_code in [200, 201]:
            return email, password
            
        return None, None
    except Exception as e:
        logger.error(f"Error creando correo: {e}")
        return None, None

def obtener_token_jwt(email, password):
    try:
        resp = requests.post(f"{API_BASE}/token", json={
            "address": email,
            "password": password
        }, timeout=10)
        
        if resp.status_code == 200:
            return resp.json().get("token")
        return None
    except Exception as e:
        logger.error(f"Error obteniendo token: {e}")
        return None

def buscar_codigo_en_mail_tm(email, password):
    """
    Busca el código haciendo reintentos durante unos segundos por si Disney tarda en enviar el correo.
    """
    for intento in range(6):
        try:
            token = obtener_token_jwt(email, password)
            if not token:
                time.sleep(3)
                continue
                
            headers = {"Authorization": f"Bearer {token}"}
            resp = requests.get(f"{API_BASE}/messages", headers=headers, timeout=10)
            
            if resp.status_code == 200:
                mensajes = resp.json().get("hydra:member", [])
                if mensajes:
                    # Tomar el mensaje más reciente
                    msg_id = mensajes[0]['id']
                    # Obtener el contenido completo del mensaje
                    msg_resp = requests.get(f"{API_BASE}/messages/{msg_id}", headers=headers, timeout=10)
                    
                    if msg_resp.status_code == 200:
                        data_msg = msg_resp.json()
                        texto_completo = data_msg.get("text", "") or data_msg.get("intro", "")
                        
                        # Buscar código de 4 a 6 dígitos
                        match = re.search(r"\b(\d{4,6})\b", texto_completo)
                        if match:
                            return match.group(1)
        except Exception as e:
            logger.error(f"Error revisando mensajes: {e}")
            
        time.sleep(4) # Esperar 4 segundos antes del siguiente intento
        
    return None

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in user_credits:
        user_credits[user_id] = CREDITOS_INICIALES

    keyboard = [
        [InlineKeyboardButton("🎟️ Generar Correo y Pedir Código", callback_data="crear_correo")],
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
    elif query.data == "crear_correo":
        if user_credits.get(user_id, CREDITOS_INICIALES) <= 0:
            await query.message.edit_text("❌ No tienes créditos suficientes.")
            return
            
        await query.message.edit_text("⏳ Generando tu correo temporal automático...")
        
        email, password = crear_correo_temporal()
        if not email:
            await query.message.edit_text("❌ Error al generar el correo. Inténtalo de nuevo.")
            return
            
        # Guardamos las credenciales del usuario
        user_emails[user_id] = {"email": email, "password": password}
        user_state[user_id] = "esperando_codigo"
        
        keyboard_buscar = [
            [InlineKeyboardButton("🔍 Ya pedí el código, buscar ahora", callback_data="buscar_codigo")]
        ]
        
        await query.message.edit_text(
            f"✅ **¡Correo generado con éxito!**\n\n"
            f"Copia este correo y úsalo en Disney+:\n`{email}`\n\n"
            f"Una vez que pidas el código en la plataforma, presiona el botón de abajo:",
            reply_markup=InlineKeyboardMarkup(keyboard_buscar),
            parse_mode="Markdown"
        )
    elif query.data == "buscar_codigo":
        if user_id not in user_emails:
            await query.message.edit_text("❌ Primero genera un correo usando el botón de inicio (/start).")
            return
            
        datos = user_emails[user_id]
        await query.message.edit_text(f"⏳ Buscando código en `{datos['email']}` (esperando mensaje)...", parse_mode="Markdown")
        
        codigo = buscar_codigo_en_mail_tm(datos['email'], datos['password'])
        
        if codigo:
            user_credits[user_id] = user_credits.get(user_id, CREDITOS_INICIALES) - 1
            user_state.pop(user_id, None)
            await query.message.edit_text(
                f"✅ **¡Código encontrado!**\n\n"
                f"Código: **{codigo}**\n\n"
                f"Te quedan **{user_credits[user_id]} créditos**.",
                parse_mode="Markdown"
            )
        else:
            keyboard_reintentar = [
                [InlineKeyboardButton("🔄 Reintentar búsqueda", callback_data="buscar_codigo")]
            ]
            await query.message.edit_text(
                "❌ Aún no llega el mensaje de Disney.\n"
                "Asegúrate de haberle dado clic en enviar código y presiona reintentar:",
                reply_markup=InlineKeyboardMarkup(keyboard_reintentar)
            )

if __name__ == "__main__":
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.run_polling()
