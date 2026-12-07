# 🏠 Buscacasa

**Alertas de casas y departamentos nuevos de MercadoLibre en Telegram, apenas se publican.**

Buscacasa revisa MercadoLibre Inmuebles cada 30 minutos y te manda por Telegram, con foto,
solo las propiedades nuevas que cumplen con lo que buscás: venta o alquiler, tipo, zona y
localidades, precio en dólares o pesos, dormitorios, ambientes, baños, metros cuadrados,
jardín, pileta, apto crédito y a estrenar/usado. Se puede buscar en partidos enteros o en barrios puntuales (por ejemplo, Ciudad Jardín Lomas del Palomar). Funciona gratis en GitHub: no hace falta
dejar ninguna computadora prendida.

## 👉 Panel de instalación y configuración

**https://danielorti-gh.github.io/buscacasa-plantilla/**

Desde el panel, sin saber programar, podés:
- **Instalarlo** paso a paso (unos 15 minutos).
- **Elegir qué buscar** con un formulario, y ver cada búsqueda en MercadoLibre antes de guardarla.
- **Ver si está funcionando**, correrlo a mano o pausarlo.

## Resumen de la instalación

1. **Crear tu copia:** botón verde **Use this template → Create a new repository** (elegí *Private*).
2. **Crear un bot de Telegram** con [@BotFather](https://t.me/BotFather) (`/newbot`).
3. **Guardar dos secretos** en tu copia (*Settings → Secrets and variables → Actions*):
   `TELEGRAM_BOT_TOKEN` y `TELEGRAM_CHAT_ID`. El panel te ayuda a obtenerlos.
4. **Elegir qué buscar** en el panel y pegar el resultado en `config.yaml`.
5. **Encenderlo:** *Actions → Buscar propiedades → Run workflow*.

## Preguntas rápidas

- **¿Cuesta algo?** No. Usa unos 1.500 de los 2.000 minutos gratis por mes de GitHub.
- **¿Usa mi cuenta de MercadoLibre?** No. Lee los avisos públicos, sin iniciar sesión.
- **¿Busca en Zonaprop o Argenprop?** Por ahora no: bloquean a los programas automáticos.

---

<details>
<summary><b>Para personas técnicas</b></summary>

### Estructura
| Archivo | Qué hace |
|---|---|
| `main.py` | Orquesta: busca, avisa de búsquedas nuevas, notifica y guarda lo ya enviado |
| `buscacasa/mercadolibre.py` | Arma la URL de MercadoLibre con los filtros y lee los avisos (objetos `polycard`) |
| `buscacasa/telegram.py` | Mensajes con foto (`sendPhoto`, con respaldo de texto) |
| `buscacasa/estado.py` | Avisos ya enviados (60 días), búsquedas iniciadas y alertas |
| `config.yaml` | Qué buscar (lo genera el panel) |
| `docs/` | El panel web (GitHub Pages); `docs/logica.js` arma la misma URL que Python |
| `.github/workflows/buscar.yml` | Corre cada 30 min en GitHub Actions |

### Correrlo en tu PC
```bash
pip install -r requirements.txt
cp .env.example .env          # completar token y chat id
python main.py --dry-run      # muestra qué encontraría, sin enviar
python main.py --test-telegram
python main.py
```

### Detalles
- La API pública de búsqueda de MercadoLibre exige autenticación desde 2025; se lee la web pública.
- Los filtros de características se mandan como sufijos (`_BEDROOMS_3-*`, `_SUITABLE*FOR*MORTGAGE*LOAN_242085`)
  y MercadoLibre los reordena solo; escritos dentro de la ruta en otro orden, pierden la zona.
- Una localidad que MercadoLibre no reconoce se detecta (redirección a búsqueda de texto o 404) y se avisa por Telegram una vez.
- La primera vez que corre cada búsqueda no manda los avisos existentes: manda un resumen con links.
- Si MercadoLibre bloquea todas las búsquedas ~3 horas seguidas, avisa por Telegram.
</details>
