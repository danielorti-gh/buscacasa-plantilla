"""MercadoLibre Inmuebles: arma la dirección de búsqueda con los filtros y lee los avisos.

Los filtros van en la dirección de la página, igual que cuando se eligen en la web:
  https://inmuebles.mercadolibre.com.ar/casas/venta/bsas-gba-norte/tigre/_PriceRange_0USD-200000USD_...
Los filtros "de sufijo" (_BEDROOMS_3-*, _SUITABLE*FOR*MORTGAGE*LOAN_242085, ...) se usan siempre,
porque MercadoLibre los reordena solo; escritos como parte de la ruta en otro orden pierden la zona.
"""
import json
import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field

import requests

log = logging.getLogger(__name__)

BASE = "https://inmuebles.mercadolibre.com.ar"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Accept-Language": "es-AR,es;q=0.9",
}
SI = "242085"  # valor de MercadoLibre para "sí" en filtros de características
CONDICION = {"nuevo": "2230284", "usado": "2230581"}
TIPOS = ("casas", "departamentos", "ph")
OPERACIONES = ("venta", "alquiler")
POR_PAGINA = 48
M2 = "m%C2%B2"  # "m²" codificado

# Cómo figura cada zona al final de la ubicación de un aviso (para verificar)
ETIQUETA_ZONA = {
    "capital-federal": "capital federal",
    "bsas-gba-norte": "g.b.a. norte",
    "bsas-gba-oeste": "g.b.a. oeste",
    "bsas-gba-sur": "g.b.a. sur",
    "buenos-aires-interior": "buenos aires interior",
    "bsas-costa-atlantica": "costa atlantica",
    "cordoba": "cordoba",
    "santa-fe": "santa fe",
    "mendoza": "mendoza",
}


class UbicacionNoReconocida(Exception):
    """MercadoLibre no reconoce la localidad: convierte la búsqueda en texto libre y pierde la zona."""


@dataclass
class Aviso:
    id: str
    titulo: str
    url: str
    precio: float = None
    moneda: str = ""
    tipo_operacion: str = ""  # ej. "Casa en venta"
    detalles: list = field(default_factory=list)  # ej. ["3 dormitorios", "2 baños", "120 m² cubiertos"]
    ubicacion: str = ""
    foto: str = ""
    inmobiliaria: str = ""
    emprendimiento: bool = False
    busqueda: str = ""


def norm(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return texto.lower().strip()


def slug(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", norm(texto)).strip("-")


def ruta_localidad(localidad: str) -> str:
    """"tigre" (partido) o "tres-de-febrero/ciudad-jardin-lomas-del-palomar" (barrio dentro del partido)."""
    tramos = (x.strip() for x in str(localidad or "").split("/"))
    # un tramo que ya es un id de MercadoLibre se respeta tal cual (algunos llevan "---")
    return "/".join(t if re.fullmatch(r"[a-z0-9-]+", t) else slug(t) for t in tramos if slug(t))


def nombre_localidad(localidad: str) -> str:
    """Nombre legible del último tramo: "tres-de-febrero/ciudad-jardin" -> "Ciudad Jardin"."""
    return " ".join(p for p in ruta_localidad(localidad).split("/")[-1].split("-") if p).title()


def _rango_m2(minimo, maximo):
    a = f"{int(minimo)}{M2}" if minimo else "*"
    b = f"{int(maximo)}{M2}" if maximo else "*"
    return f"{a}-{b}"


def construir_url(b: dict, localidad: str = None, desde: int = 1, solo_hoy: bool = True) -> str:
    tipo = b.get("tipo", "casas")
    operacion = b.get("operacion", "venta")
    if tipo not in TIPOS:
        raise ValueError(f"tipo inválido: {tipo!r} (usar {', '.join(TIPOS)})")
    if operacion not in OPERACIONES:
        raise ValueError(f"operación inválida: {operacion!r} (usar {', '.join(OPERACIONES)})")

    partes = [tipo, operacion]
    if b.get("excluir_emprendimientos", True):
        partes.append("propiedades-individuales")
    if b.get("zona"):
        partes.append(slug(b["zona"]))
        if ruta_localidad(localidad):
            partes.append(ruta_localidad(localidad))

    f = []
    moneda = str(b.get("moneda", "USD")).upper()
    if b.get("precio_min") or b.get("precio_max"):
        f.append(f"_PriceRange_{int(b.get('precio_min') or 0)}{moneda}-{int(b.get('precio_max') or 0)}{moneda}")
    if b.get("dormitorios_min"):
        f.append(f"_BEDROOMS_{int(b['dormitorios_min'])}-*")
    if b.get("ambientes_min"):
        f.append(f"_ROOMS_{int(b['ambientes_min'])}-*")
    if b.get("banos_min"):
        f.append(f"_FULL*BATHROOMS_{int(b['banos_min'])}-*")
    if b.get("superficie_total_min") or b.get("superficie_total_max"):
        f.append("_TOTAL*AREA_" + _rango_m2(b.get("superficie_total_min"), b.get("superficie_total_max")))
    if b.get("superficie_cubierta_min") or b.get("superficie_cubierta_max"):
        f.append("_COVERED*AREA_" + _rango_m2(b.get("superficie_cubierta_min"), b.get("superficie_cubierta_max")))
    if b.get("jardin"):
        f.append(f"_HAS*GARDEN_{SI}")
    if b.get("pileta"):
        f.append(f"_HAS*SWIMMING*POOL_{SI}")
    if b.get("apto_credito"):
        f.append(f"_SUITABLE*FOR*MORTGAGE*LOAN_{SI}")
    if b.get("condicion") in CONDICION:
        f.append(f"_ITEM*CONDITION_{CONDICION[b['condicion']]}")
    if solo_hoy:
        f.append("_PublishedToday_YES")
    if desde > 1:
        f.append(f"_Desde_{desde}")
    f.append("_NoIndex_True")
    return f"{BASE}/{'/'.join(partes)}/{''.join(f)}"


# ---------------------------------------------------------------------------
# Lectura de avisos
# ---------------------------------------------------------------------------
def _polycards(html: str):
    """Los avisos vienen como objetos JSON "polycard" dentro de la página."""
    pos = 0
    while True:
        i = html.find('"polycard":', pos)
        if i < 0:
            return
        j = html.find("{", i)
        prof, k = 0, j
        for k in range(j, len(html)):
            ch = html[k]
            if ch == "{":
                prof += 1
            elif ch == "}":
                prof -= 1
                if prof == 0:
                    break
        pos = k
        try:
            yield json.loads(html[j:k + 1])
        except ValueError:
            continue


def _texto(comp, tipo):
    c = comp.get(tipo) or {}
    return (c.get(tipo) or {}).get("text", "")


def aviso_desde_polycard(pc: dict) -> Aviso:
    meta = pc.get("metadata", {})
    comp = {}
    for c in pc.get("components", []):
        comp.setdefault(c.get("type"), c)
    precio = ((comp.get("price") or {}).get("price") or {}).get("current_price") or {}
    fotos = (pc.get("pictures") or {}).get("pictures") or []
    vendedor = re.sub(r"\{[^}]*\}", "", _texto(comp, "seller")).strip()
    url = meta.get("url", "")
    return Aviso(
        id=meta.get("id", ""),
        titulo=((comp.get("title") or {}).get("title") or {}).get("text", ""),
        url=("https://" + url.split("#")[0]) if url and not url.startswith("http") else url,
        precio=precio.get("value"),
        moneda=precio.get("currency", ""),
        tipo_operacion=_texto(comp, "headline"),
        detalles=((comp.get("attributes_list") or {}).get("attributes_list") or {}).get("texts", []),
        ubicacion=_texto(comp, "location"),
        foto=f"https://http2.mlstatic.com/D_NQ_NP_{fotos[0]['id']}-O.jpg" if fotos else "",
        inmobiliaria=vendedor,
        emprendimiento=any(c.get("id") == "project" for c in pc.get("components", [])),
    )


def _pedir(url: str):
    """GET con reintentos ante límite de pedidos. Devuelve la respuesta o None si bloqueado."""
    for espera in (0, 8, 20):
        time.sleep(espera)
        try:
            r = requests.get(url, headers=HEADERS, timeout=25)
        except requests.RequestException as e:
            log.warning("Error de red con MercadoLibre: %s", e)
            return None
        if r.status_code not in (403, 429):
            return r
        log.warning("MercadoLibre devolvió %s, reintentando…", r.status_code)
    return None


def ubicacion_coincide(aviso: Aviso, zona: str, localidad: str = None) -> bool:
    texto = f"-{slug(aviso.ubicacion)}-"
    # partido y, si hay, barrio: cada tramo tiene que figurar en la ubicación del aviso
    if any(f"-{slug(tramo)}-" not in texto for tramo in ruta_localidad(localidad).split("/") if tramo):
        return False
    etiqueta = ETIQUETA_ZONA.get(slug(zona or ""))
    return not etiqueta or norm(aviso.ubicacion).replace("-", " ").endswith(etiqueta)


def buscar(b: dict, max_paginas: int = 2, solo_hoy: bool = True):
    """Devuelve (avisos, bloqueado, localidades_no_reconocidas)."""
    avisos, vistos, no_reconocidas = [], set(), []
    bloqueado = False
    localidades = b.get("localidades") or [None]
    for localidad in localidades:
        for pagina in range(max_paginas):
            url = construir_url(b, localidad, desde=1 + pagina * POR_PAGINA, solo_hoy=solo_hoy)
            r = _pedir(url)
            if r is None:
                bloqueado = pagina == 0 and not avisos
                break
            if r.status_code == 404 and pagina == 0 and localidad:
                no_reconocidas.append(localidad)  # con muchos filtros, ML responde 404 en vez de redirigir
                break
            if r.status_code != 200:
                log.warning("MercadoLibre devolvió %s para %s", r.status_code, url)
                break
            # Si la localidad no existe, ML la convierte en texto libre y pierde la zona
            if pagina == 0 and localidad and f"/{slug(b.get('zona', ''))}/{ruta_localidad(localidad)}/" not in r.url:
                no_reconocidas.append(localidad)
                break
            en_pagina = 0
            for pc in _polycards(r.text):
                a = aviso_desde_polycard(pc)
                if not a.id or a.id in vistos:
                    continue
                vistos.add(a.id)
                en_pagina += 1
                if b.get("excluir_emprendimientos", True) and a.emprendimiento:
                    continue
                if not ubicacion_coincide(a, b.get("zona"), localidad):
                    log.info("Descartado por ubicación: %s | %s", a.titulo, a.ubicacion)
                    continue
                a.busqueda = b.get("nombre", "")
                avisos.append(a)
            if en_pagina < POR_PAGINA:  # no hay más páginas
                break
            time.sleep(2)
        time.sleep(2)
    return avisos, bloqueado, no_reconocidas
