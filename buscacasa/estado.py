"""Recuerda qué avisos ya se notificaron, qué búsquedas ya arrancaron y qué alertas se mandaron."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

DIAS_RETENCION = 60


class Estado:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        data = json.loads(ruta.read_text("utf-8")) if ruta.exists() else {}
        self.vistos = data.get("vistos", {})  # id -> fecha ISO
        self.busquedas_iniciadas = set(data.get("busquedas_iniciadas", []))
        self.alertas = set(data.get("alertas", []))  # alertas ya enviadas (para no repetirlas)
        self.bloqueos_seguidos = int(data.get("bloqueos_seguidos", 0))
        # Juntados en una revisión silenciosa (--juntar), para mandar en la próxima revisión normal
        self.pendientes = data.get("pendientes", [])  # avisos como dict
        self.mensajes_pendientes = data.get("mensajes_pendientes", [])

    def visto(self, aviso_id: str) -> bool:
        return aviso_id in self.vistos

    def marcar(self, aviso_id: str):
        self.vistos[aviso_id] = datetime.now(timezone.utc).isoformat()

    def guardar(self):
        limite = datetime.now(timezone.utc) - timedelta(days=DIAS_RETENCION)
        self.vistos = {k: v for k, v in self.vistos.items() if datetime.fromisoformat(v) > limite}
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text(json.dumps({
            "vistos": self.vistos,
            "busquedas_iniciadas": sorted(self.busquedas_iniciadas),
            "alertas": sorted(self.alertas),
            "bloqueos_seguidos": self.bloqueos_seguidos,
            "pendientes": self.pendientes,
            "mensajes_pendientes": self.mensajes_pendientes,
        }, indent=1), "utf-8")
