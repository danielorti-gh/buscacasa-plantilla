"""Buscacasa: revisa avisos inmobiliarios nuevos en MercadoLibre y los manda a Telegram.

Uso:
    python main.py              # corrida normal
    python main.py --dry-run    # muestra lo que encontraría, no envía ni guarda
    python main.py --juntar     # revisa sin avisar: guarda lo nuevo para la próxima corrida normal
    python main.py --test-telegram
"""
import argparse
import html
import logging
import os
import sys
from dataclasses import asdict
from pathlib import Path

import yaml

from buscacasa import mercadolibre as ml
from buscacasa.estado import Estado
from buscacasa.telegram import Telegram

RAIZ = Path(__file__).parent
AVISAR_TRAS_BLOQUEOS = 6  # corridas seguidas bloqueadas antes de avisar
log = logging.getLogger("buscacasa")


def cargar_env():
    env = RAIZ / ".env"
    if not env.exists():
        return
    for linea in env.read_text("utf-8").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#") and "=" in linea:
            k, v = linea.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def clave_busqueda(b: dict) -> str:
    """Identifica una búsqueda por sus filtros: si cambian, se considera una búsqueda nueva."""
    return ml.construir_url(b, solo_hoy=False) + "|" + ",".join(b.get("localidades") or [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--test-telegram", action="store_true")
    ap.add_argument("--juntar", action="store_true",
                    help="revisar sin mandar nada; lo nuevo se manda en la próxima corrida normal")
    ap.add_argument("--config", default=str(RAIZ / "config.yaml"))
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cargar_env()
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    tg = Telegram(token, chat) if token and chat else None
    if not tg and not args.dry_run:
        sys.exit("Faltan TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID (ver README).")
    if args.test_telegram:
        sys.exit(0 if tg.enviar("✅ Buscacasa conectado. Te voy a avisar de propiedades nuevas acá.") else 1)

    cfg = yaml.safe_load(Path(args.config).read_text("utf-8")) or {}
    estado = Estado(RAIZ / "data" / "vistos.json")
    solo_hoy = cfg.get("solo_publicados_hoy", True)
    max_paginas = int(cfg.get("max_paginas", 2))
    tope = int(cfg.get("max_avisos_por_corrida", 15))
    busquedas = cfg.get("busquedas") or []

    mensajes, a_enviar, bloqueadas = [], [], 0
    for b in busquedas:
        nombre = b.get("nombre") or f"{b.get('tipo', 'casas')} en {b.get('operacion', 'venta')}"
        b["nombre"] = nombre
        avisos, bloqueado, no_reconocidas = ml.buscar(b, max_paginas, solo_hoy)
        bloqueadas += bloqueado
        log.info("%s: %d avisos%s", nombre, len(avisos), " (BLOQUEADO)" if bloqueado else "")

        for loc in no_reconocidas:
            alerta = f"localidad:{ml.slug(b.get('zona', ''))}/{ml.ruta_localidad(loc)}"
            log.warning("MercadoLibre no reconoce la localidad %r en %r", loc, b.get("zona"))
            if alerta not in estado.alertas:
                estado.alertas.add(alerta)
                mensajes.append(f"⚠️ <b>Buscacasa:</b> MercadoLibre no reconoce la localidad "
                                f"“{html.escape(loc)}” en la búsqueda “{html.escape(nombre)}”. "
                                "Revisala en el panel (Qué buscar) y elegí una de la lista.")

        nuevos = [a for a in avisos if not estado.visto(a.id)]
        clave = clave_busqueda(b)
        if clave not in estado.busquedas_iniciadas and not bloqueado:
            # Primera vez: no se inunda el chat con lo que ya estaba publicado
            estado.busquedas_iniciadas.add(clave)
            for a in nuevos:
                estado.marcar(a.id)
            locs = [l for l in (b.get("localidades") or [None]) if l not in no_reconocidas]
            links = ", ".join(
                f'<a href="{html.escape(ml.construir_url(b, l, solo_hoy=solo_hoy), quote=True)}">'
                f'{html.escape(ml.nombre_localidad(l)) if l else "verlos en MercadoLibre"}</a>'
                for l in locs)
            mensajes.append(f"🟢 <b>Búsqueda activada:</b> {html.escape(nombre)}\n"
                            f"Hay {len(nuevos)} avisos {'publicados hoy' if solo_hoy else 'actuales'} ({links}). "
                            "Desde ahora te aviso de cada uno nuevo.")
            if args.dry_run:  # en modo prueba se muestran igual
                a_enviar += nuevos
            continue
        a_enviar += nuevos

    # Bloqueos de MercadoLibre
    if busquedas and bloqueadas == len(busquedas):
        estado.bloqueos_seguidos += 1
        log.warning("MercadoLibre bloqueó todas las búsquedas (%d corridas seguidas)", estado.bloqueos_seguidos)
    else:
        estado.bloqueos_seguidos = 0
    if estado.bloqueos_seguidos == AVISAR_TRAS_BLOQUEOS:
        mensajes.append("⚠️ <b>Buscacasa:</b> hace varias revisiones seguidas que MercadoLibre no responde a las búsquedas. "
                        "Suele resolverse solo; si sigue así mañana, avisá a quien te lo instaló.")

    # Sin repetir entre búsquedas
    unicos = list({a.id: a for a in a_enviar}.values())
    log.info("Total a notificar: %d", len(unicos))

    if args.juntar and not args.dry_run:
        # Revisión silenciosa: se guarda todo para mandarlo en la próxima revisión normal
        ya = {d["id"] for d in estado.pendientes}
        estado.pendientes += [asdict(a) for a in unicos if a.id not in ya]
        estado.mensajes_pendientes += mensajes
        log.info("Modo juntar: %d avisos pendientes para la próxima revisión", len(estado.pendientes))
        estado.guardar()
        return

    # Lo juntado en la revisión silenciosa va primero
    if estado.pendientes and not args.dry_run:
        guardados = [ml.Aviso(**d) for d in estado.pendientes]
        unicos = list({a.id: a for a in guardados + unicos}.values())
        mensajes = estado.mensajes_pendientes + mensajes
        estado.pendientes, estado.mensajes_pendientes = [], []

    if args.dry_run:
        for m in mensajes:
            print("[mensaje]", m.replace("\n", " "))
        for a in unicos:
            print(f"- {a.moneda} {a.precio} | {a.titulo} | {' | '.join(a.detalles)} | {a.ubicacion}\n  {a.url}")
        return

    for m in mensajes:
        tg.enviar(m)
    enviar, resto = unicos[:tope], unicos[tope:]
    for a in enviar:
        if tg.enviar_aviso(a):
            estado.marcar(a.id)
    if resto:
        tg.enviar(f"➕ Hay {len(resto)} avisos nuevos más. Te los marco como vistos para no saturar el chat; "
                  "si querés recibir más por vez, subí el máximo en el panel.")
        for a in resto:
            estado.marcar(a.id)
    estado.guardar()


if __name__ == "__main__":
    main()
