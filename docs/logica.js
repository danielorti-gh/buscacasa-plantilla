/* Buscacasa - lógica del panel (sin dependencias del navegador, testeable con Node).
 * Convierte entre el formulario y config.yaml, y arma la dirección de MercadoLibre
 * (misma lógica que buscacasa/mercadolibre.py -> construir_url). */
(function (root) {
  "use strict";

  const BASE = "https://inmuebles.mercadolibre.com.ar";
  const SI = "242085";
  const CONDICION = { nuevo: "2230284", usado: "2230581" };
  const M2 = "m%C2%B2";

  const ZONAS = [
    { id: "capital-federal", nombre: "Capital Federal (CABA)" },
    { id: "bsas-gba-norte", nombre: "GBA Norte" },
    { id: "bsas-gba-oeste", nombre: "GBA Oeste" },
    { id: "bsas-gba-sur", nombre: "GBA Sur" },
    { id: "buenos-aires-interior", nombre: "Buenos Aires interior" },
    { id: "bsas-costa-atlantica", nombre: "Costa Atlántica" },
    { id: "cordoba", nombre: "Córdoba" },
    { id: "santa-fe", nombre: "Santa Fe" },
    { id: "mendoza", nombre: "Mendoza" },
  ];

  // Localidades y barrios verificados contra MercadoLibre (id de la dirección -> nombre)
  const LOCALIDADES = {
    "capital-federal": ["palermo", "belgrano", "recoleta", "caballito", "villa-urquiza", "nunez", "colegiales", "villa-crespo",
      "almagro", "flores", "villa-devoto", "saavedra", "villa-del-parque", "coghlan", "puerto-madero", "san-telmo", "balvanera",
      "boedo", "parque-chas", "villa-pueyrredon", "mataderos", "liniers", "floresta", "villa-luro", "barracas", "chacarita",
      "parque-patricios", "monserrat", "retiro", "san-nicolas", "villa-ortuzar", "agronomia", "versalles", "monte-castro",
      "parque-avellaneda", "nueva-pompeya", "constitucion", "san-cristobal", "la-boca"],
    "bsas-gba-norte": ["vicente-lopez", "san-isidro", "tigre", "san-fernando", "escobar", "pilar", "general-san-martin",
      "san-miguel", "malvinas-argentinas", "jose-c-paz"],
    "bsas-gba-oeste": ["moron", "ituzaingo", "hurlingham", "tres-de-febrero", "la-matanza", "merlo", "moreno",
      "general-rodriguez"],
    "bsas-gba-sur": ["avellaneda", "lanus", "lomas-de-zamora", "quilmes", "berazategui", "almirante-brown",
      "esteban-echeverria", "ezeiza", "florencio-varela", "la-plata", "presidente-peron"],
  };
  // Nombres con tilde u otra forma de escribirse
  const NOMBRES_ESPECIALES = {
    "vicente-lopez": "Vicente López", "san-nicolas": "San Nicolás", "nunez": "Núñez", "moron": "Morón", "ituzaingo": "Ituzaingó", "lanus": "Lanús", "jose-c-paz": "José C. Paz",
    "general-san-martin": "General San Martín", "esteban-echeverria": "Esteban Echeverría",
    "presidente-peron": "Presidente Perón", "general-rodriguez": "General Rodríguez", "villa-ortuzar": "Villa Ortúzar",
    "agronomia": "Agronomía", "constitucion": "Constitución", "san-cristobal": "San Cristóbal", "villa-pueyrredon": "Villa Pueyrredón",
  };

  function slug(t) {
    return String(t || "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase()
      .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  }
  function nombreLocalidad(id) {
    if (NOMBRES_ESPECIALES[id]) return NOMBRES_ESPECIALES[id];
    return id.split("-").map((p, i) => (i > 0 && ["de", "del", "y"].includes(p)) || p.length === 1
      ? (p.length === 1 ? p.toUpperCase() + "." : p) : p[0].toUpperCase() + p.slice(1)).join(" ");
  }
  // Acepta "Vicente López" o "vicente-lopez"
  function localidadId(texto, zona) {
    const s = slug(texto);
    const lista = LOCALIDADES[zona] || [];
    return lista.includes(s) ? s : s;
  }
  function localidadConocida(id, zona) {
    return (LOCALIDADES[zona] || []).includes(id);
  }

  const num = (v) => { const n = Number(v); return Number.isFinite(n) && n > 0 ? Math.round(n) : 0; };
  function rangoM2(min, max) {
    return (num(min) ? `${num(min)}${M2}` : "*") + "-" + (num(max) ? `${num(max)}${M2}` : "*");
  }

  // Igual a construir_url() de mercadolibre.py
  function construirUrl(b, localidad, opciones) {
    const o = Object.assign({ desde: 1, soloHoy: true }, opciones || {});
    const partes = [b.tipo || "casas", b.operacion || "venta"];
    if (b.excluir_emprendimientos !== false) partes.push("propiedades-individuales");
    if (b.zona) {
      partes.push(slug(b.zona));
      if (localidad) partes.push(slug(localidad));
    }
    const f = [];
    const moneda = String(b.moneda || "USD").toUpperCase();
    if (num(b.precio_min) || num(b.precio_max)) f.push(`_PriceRange_${num(b.precio_min)}${moneda}-${num(b.precio_max)}${moneda}`);
    if (num(b.dormitorios_min)) f.push(`_BEDROOMS_${num(b.dormitorios_min)}-*`);
    if (num(b.ambientes_min)) f.push(`_ROOMS_${num(b.ambientes_min)}-*`);
    if (num(b.banos_min)) f.push(`_FULL*BATHROOMS_${num(b.banos_min)}-*`);
    if (num(b.superficie_total_min) || num(b.superficie_total_max)) f.push("_TOTAL*AREA_" + rangoM2(b.superficie_total_min, b.superficie_total_max));
    if (num(b.superficie_cubierta_min) || num(b.superficie_cubierta_max)) f.push("_COVERED*AREA_" + rangoM2(b.superficie_cubierta_min, b.superficie_cubierta_max));
    if (b.jardin) f.push(`_HAS*GARDEN_${SI}`);
    if (b.pileta) f.push(`_HAS*SWIMMING*POOL_${SI}`);
    if (b.apto_credito) f.push(`_SUITABLE*FOR*MORTGAGE*LOAN_${SI}`);
    if (CONDICION[b.condicion]) f.push(`_ITEM*CONDITION_${CONDICION[b.condicion]}`);
    if (o.soloHoy) f.push("_PublishedToday_YES");
    if (o.desde > 1) f.push(`_Desde_${o.desde}`);
    f.push("_NoIndex_True");
    return `${BASE}/${partes.join("/")}/${f.join("")}`;
  }

  function busquedaVacia() {
    return {
      nombre: "", operacion: "venta", tipo: "casas", zona: "bsas-gba-norte", localidades: [],
      moneda: "USD", precio_min: 0, precio_max: 0, dormitorios_min: 0, ambientes_min: 0, banos_min: 0,
      superficie_total_min: 0, superficie_total_max: 0, superficie_cubierta_min: 0, superficie_cubierta_max: 0,
      jardin: false, pileta: false, apto_credito: false, condicion: "cualquiera", excluir_emprendimientos: true,
    };
  }
  function configVacia() {
    return { solo_publicados_hoy: true, max_paginas: 2, max_avisos_por_corrida: 15, busquedas: [] };
  }

  const CAMPOS_NUM = ["precio_min", "precio_max", "dormitorios_min", "ambientes_min", "banos_min",
    "superficie_total_min", "superficie_total_max", "superficie_cubierta_min", "superficie_cubierta_max"];
  const CAMPOS_BOOL = ["jardin", "pileta", "apto_credito"];

  function normalizarBusqueda(b) {
    const v = busquedaVacia();
    const r = Object.assign(v, b || {});
    r.nombre = String(r.nombre || "");
    r.operacion = ["venta", "alquiler"].includes(r.operacion) ? r.operacion : "venta";
    r.tipo = ["casas", "departamentos", "ph"].includes(r.tipo) ? r.tipo : "casas";
    r.zona = slug(r.zona);
    r.localidades = (r.localidades || []).map(slug).filter(Boolean).filter((x, i, a) => a.indexOf(x) === i);
    r.moneda = String(r.moneda || "USD").toUpperCase() === "ARS" ? "ARS" : "USD";
    CAMPOS_NUM.forEach((k) => { r[k] = num(r[k]); });
    CAMPOS_BOOL.forEach((k) => { r[k] = !!r[k]; });
    r.condicion = ["nuevo", "usado"].includes(r.condicion) ? r.condicion : "cualquiera";
    r.excluir_emprendimientos = r.excluir_emprendimientos !== false;
    return r;
  }

  function desdeObjeto(o) {
    o = o || {};
    const c = configVacia();
    c.solo_publicados_hoy = o.solo_publicados_hoy !== false;
    if (o.max_paginas) c.max_paginas = num(o.max_paginas) || 2;
    if (o.max_avisos_por_corrida) c.max_avisos_por_corrida = num(o.max_avisos_por_corrida) || 15;
    c.busquedas = (o.busquedas || []).map(normalizarBusqueda);
    return c;
  }

  // ---- YAML con comentarios ----
  function q(s) { return "'" + String(s).replace(/'/g, "''") + "'"; }
  function aYaml(c) {
    let y = "";
    y += "# ============================================================\n";
    y += "#  Buscacasa - configuración\n";
    y += "#  Generada con el panel de Buscacasa. Podés volver a editarla ahí.\n";
    y += "# ============================================================\n\n";
    y += "# Mirar solo avisos publicados hoy (recomendado: así te enterás primero)\n";
    y += `solo_publicados_hoy: ${!!c.solo_publicados_hoy}\n`;
    y += "# Páginas de resultados por búsqueda y localidad (48 avisos por página)\n";
    y += `max_paginas: ${num(c.max_paginas) || 2}\n`;
    y += "# Máximo de avisos que se mandan en cada revisión (el resto se resume)\n";
    y += `max_avisos_por_corrida: ${num(c.max_avisos_por_corrida) || 15}\n\n`;
    const bs = c.busquedas.map(normalizarBusqueda);
    if (!bs.length) return y + "busquedas: []\n";
    y += "busquedas:\n";
    bs.forEach((b, i) => {
      y += `  - nombre: ${q(b.nombre || "Búsqueda " + (i + 1))}\n`;
      y += `    operacion: ${b.operacion}\n`;
      y += `    tipo: ${b.tipo}\n`;
      y += `    zona: ${b.zona}\n`;
      y += `    localidades: [${b.localidades.map(q).join(", ")}]\n`;
      y += `    moneda: ${b.moneda}\n`;
      CAMPOS_NUM.forEach((k) => { y += `    ${k}: ${b[k]}\n`; });
      CAMPOS_BOOL.forEach((k) => { y += `    ${k}: ${b[k]}\n`; });
      y += `    condicion: ${b.condicion}\n`;
      y += `    excluir_emprendimientos: ${b.excluir_emprendimientos}\n`;
    });
    return y;
  }

  function avisos(c) {
    const a = [];
    if (!c.busquedas.length) a.push("Agregá al menos una búsqueda.");
    c.busquedas.forEach((b, i) => {
      const n = `Búsqueda ${i + 1}`;
      if (!b.zona) a.push(`${n}: elegí una zona.`);
      (b.localidades || []).forEach((l) => {
        if (!localidadConocida(l, b.zona)) a.push(`${n}: “${l}” no está en la lista verificada de ${b.zona}. Si MercadoLibre no la reconoce, el programa te avisa por Telegram.`);
      });
      if (num(b.precio_min) && num(b.precio_max) && num(b.precio_min) > num(b.precio_max)) a.push(`${n}: el precio mínimo es mayor que el máximo.`);
    });
    const consultas = c.busquedas.reduce((s, b) => s + Math.max(1, (b.localidades || []).length), 0);
    if (consultas > 12) a.push(`Hay ${consultas} combinaciones de búsqueda y localidad: muchas consultas seguidas pueden hacer que MercadoLibre limite los pedidos. Conviene usar zonas más amplias.`);
    return a;
  }

  function parseRepo(texto) {
    const t = String(texto || "").trim().replace(/\.git$/, "").replace(/\/+$/, "");
    const m = t.match(/github\.com\/([^/\s]+)\/([^/\s#?]+)/i) || t.match(/^([\w.-]+)\/([\w.-]+)$/);
    return m ? `${m[1]}/${m[2]}` : "";
  }

  const api = { ZONAS, LOCALIDADES, slug, nombreLocalidad, localidadId, localidadConocida, construirUrl,
    busquedaVacia, configVacia, normalizarBusqueda, desdeObjeto, aYaml, avisos, parseRepo };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.Buscacasa = api;
})(this);
