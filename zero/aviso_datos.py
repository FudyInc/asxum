"""Aviso informativo por negocio. Nunca modifica el modo de atención."""
from datetime import datetime, timezone

from . import config, saldo


def aviso(cliente, *, aceptar=None):
    datos = config.AVISO_DATOS
    with saldo._db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS avisos_datos (
            cliente TEXT, version TEXT, fecha TEXT NOT NULL, PRIMARY KEY(cliente, version))""")
        clave = (cliente, datos["version"])
        if aceptar == datos["version"]:
            con.execute("INSERT OR IGNORE INTO avisos_datos VALUES (?,?,?)",
                        (*clave, datetime.now(timezone.utc).isoformat()))
        fila = con.execute("SELECT fecha FROM avisos_datos WHERE cliente=? AND version=?", clave).fetchone()
    return {**datos, "fecha": fila[0] if fila else None}
