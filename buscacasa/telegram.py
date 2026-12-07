import html
import logging
import time

import requests

log = logging.getLogger(__name__)


def formato_precio(valor, moneda: str) -> str:
    if valor is None:
        return "Consultar precio"
    entero = f"{int(round(valor)):,}".replace(",", ".")
    return f"{'US$' if moneda == 'USD' else '$'} {entero}"


class Telegram:
    def __init__(self, token: str, chat_id: str):
        self.base = f"https://api.telegram.org/bot{token}"
        self.chat_id = chat_id

    def _post(self, metodo: str, datos: dict) -> bool:
        for _ in range(3):
            r = requests.post(f"{self.base}/{metodo}", data={"chat_id": self.chat_id, "parse_mode": "HTML", **datos}, timeout=30)
            if r.status_code == 200:
                return True
            if r.status_code == 429:  # Telegram pide esperar
                time.sleep(r.json().get("parameters", {}).get("retry_after", 5) + 1)
                continue
            log.warning("Telegram %s devolvió %s: %s", metodo, r.status_code, r.text[:200])
            return False
        return False

    def enviar(self, texto: str) -> bool:
        return self._post("sendMessage", {"text": texto, "disable_web_page_preview": "true"})

    def enviar_aviso(self, a) -> bool:
        e = html.escape
        partes = [f"🏠 <b>{e(formato_precio(a.precio, a.moneda))}</b>" + (f" · {e(a.tipo_operacion)}" if a.tipo_operacion else "")]
        if a.titulo:
            partes.append(f"<b>{e(a.titulo)}</b>")
        if a.detalles:
            partes.append("📐 " + e(" | ".join(a.detalles)))
        if a.ubicacion:
            partes.append("📍 " + e(a.ubicacion))
        if a.inmobiliaria:
            partes.append("🏢 " + e(a.inmobiliaria))
        if a.busqueda:
            partes.append("🔎 " + e(a.busqueda))
        partes.append(f'👉 <a href="{e(a.url, quote=True)}">Ver aviso</a>')
        texto = "\n".join(partes)
        ok = False
        if a.foto and len(texto) <= 1024:  # límite de texto en una foto
            ok = self._post("sendPhoto", {"photo": a.foto, "caption": texto})
        if not ok:  # sin foto, o si la foto falla
            ok = self._post("sendMessage", {"text": texto})
        time.sleep(1.1)  # ~1 mensaje por segundo por chat
        return ok
