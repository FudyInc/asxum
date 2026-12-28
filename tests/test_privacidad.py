"""Sin red. Sesiones y almacenes temporales del panel."""
import os
import unittest
from unittest.mock import patch

from tests.test_conectar import Base
from zero import auth, config, privacidad
from zero.memory import SessionMemory


class Panel(Base):
    ruta = "/api/whatsapp/privacidad?client=amigo"

    def setUp(self):
        super().setUp()
        import api
        self.api = api
        self.poner(patch("zero.whatsapp_event_review.list_event_reviews", return_value=[]))
        self.poner(patch("api_conectar._estado_whatsapp", return_value={"state": "sin_iniciar"}))
        self.bandeja = self.poner(patch("api._whatsapp_web_inbox_request", return_value={"chats": []}))
        auth.add_user("amigo", os.urandom(16).hex(), iterations=1, role="cliente", clients=["amigo"])
        self.negocio = self.entrar("amigo")
        memory = self.memoria()
        memory.add_turn("amigo", "oculto", "lead", "texto privado")
        memory.add_knowledge_gap("amigo", "consulta privada de prueba")
        memory.save()

    def cambiar(self, valor):
        r = self.http.post(self.ruta, headers=self.negocio, json={"permitir": valor})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_inventario_y_denegacion(self):
        import api_privacidad
        rutas = set()
        for path, metodos in self.api.app.openapi()["paths"].items():
            if not path.startswith("/api/"):
                continue
            for m in map(str.upper, metodos):
                if any(p in path for p in ("chats", "conversation", "attention", "/media", "/messages")):
                    self.assertTrue(api_privacidad.sensible(path, m), path)
                if not api_privacidad.sensible(path, m):
                    continue
                rutas.add((m, path))
                url = path.replace("{chat_id}", "amigo") + "?client=zeroai&client=amigo&confirm=amigo"
                res = self.http.request(m, url, headers=self.admin, json={})
                self.assertEqual(res.status_code, 403, path)
                self.assertIn("Conectar", res.text)
        self.assertIn(("POST", "/api/whatsapp/attention/linear"), rutas)
        self.assertIn(("GET", "/api/whatsapp/web/chats/{chat_id}/media"), rutas)
        self.assertIn(("GET", "/api/conversation"), rutas)
        self.bandeja.assert_not_called()
        self.puente.assert_not_called()

    def test_roles_plazo_revocacion_y_registro(self):
        chats = "/api/whatsapp/web/chats?client="
        for propio in config.PRIVACIDAD_PROPIOS:
            self.assertEqual(self.http.get(chats + propio, headers=self.admin).status_code, 200)
        for rol in ["operador", "setter", "cco"]:
            auth.add_user(rol, os.urandom(16).hex(), iterations=1, role=rol, clients=["amigo"])
            h = self.entrar(rol)
            self.assertEqual(self.http.get(chats + "amigo", headers=h).status_code, 403)
        self.assertEqual(self.http.get(chats + "amigo", headers=self.negocio).status_code, 200)
        self.assertEqual(self.http.get(chats + "otro", headers=self.negocio).status_code, 404)
        self.assertEqual(self.http.post(self.ruta, headers=self.admin, json={"permitir": True}).status_code, 403)
        resumen = self.http.get(self.ruta, headers=self.admin).json()
        self.assertEqual(resumen["pendientes"], 1)
        self.assertNotIn("privada", str(resumen))
        self.assertNotIn("registro", resumen)
        self.assertTrue(self.cambiar(True)["activo"])
        for _ in range(3):
            self.assertEqual(self.http.get(chats + "amigo", headers=self.admin).status_code, 200)
        log = self.http.get(self.ruta, headers=self.negocio).json()["registro"]
        self.assertEqual(len(log), 2)
        self.assertEqual(log[0]["accion"], "revisión")
        self.assertIn("quien", log[0])
        self.assertNotIn("privado", str(log))
        self.assertFalse(self.cambiar(False)["activo"])
        self.assertEqual(self.http.get(chats + "amigo", headers=self.admin).status_code, 403)
        with patch.object(config, "PRIVACIDAD_DIAS", 0):
            self.assertFalse(self.cambiar(True)["activo"])
        self.assertEqual(self.http.get(chats + "amigo", headers=self.admin).status_code, 403)

    def test_propuestas_del_aprendiz_y_reportes(self):
        self.poner(patch.dict(os.environ, ZERO_APRENDIZ_PATH=self.api.STATE_PATH + ".aprendiz"))
        base = "/api/conectar/aprendiz"
        rutas = (("GET", ""), ("POST", "/id/enviar"), ("POST", "/id/descartar"), ("POST", "/ejemplos/1/borrar"))
        for metodo, ruta in rutas:
            r = self.http.request(metodo, base + ruta + "?client=amigo", headers=self.admin, json={})
            self.assertEqual(r.status_code, 403, ruta)
        self.assertEqual(self.http.get(base + "?client=amigo", headers=self.negocio).status_code, 200)
        # Lo que el negocio reporta lo comparte a propósito; leer el chat para reportar es solo suyo.
        self.assertEqual(self.http.get("/api/reportes?client=amigo", headers=self.admin).status_code, 200)
        self.cambiar(True)
        self.assertEqual(self.http.get(base + "?client=amigo", headers=self.admin).status_code, 200)
        self.assertEqual(self.http.get("/api/conectar/reportes/mensajes?client=amigo&chat=x",
                                       headers=self.admin).status_code, 403)

    def test_el_chat_de_prueba_no_muestra_ejemplos_sin_permiso(self):
        visto = []
        self.poner(patch("api._agents_whatsapp", return_value=({}, "live")))
        self.poner(patch("zero.planes.es_prepago", return_value=False))
        self.poner(patch("api.Zero.converse_result", side_effect=lambda *a, **k: visto.append(k["ejemplos"]) or {"reply": "ok"}))
        probar = lambda c: self.http.post("/api/whatsapp/simulate", headers=self.admin,
                                          json={"client": c, "message": "hola"}).status_code
        self.assertEqual(probar("amigo"), 200)
        self.cambiar(True)
        self.assertEqual((probar("amigo"), probar("zeroai")), (200, 200))
        self.assertEqual(visto, [False, True, True])

    def test_clave_inicial_y_reinicio(self):
        for accion in ["creación de acceso", "cambio de contraseña"]:
            d = self.http.post("/api/accesos?client=amigo", headers=self.admin, json={"usuario": "acme"}).json()
            h = self.entrar("acme")
            self.assertEqual(self.http.post(self.ruta, headers=h, json={"permitir": True}).status_code, 403)
            log = self.http.get(self.ruta, headers=h).json()["registro"]
            self.assertEqual(log[0]["accion"], accion)
            self.assertNotIn(d["clave"], str(log))
            res = self.http.post("/api/conectar/contrasena", headers=h,
                                 json={"actual": d["clave"], "nueva": os.urandom(16).hex()})
            self.assertEqual(res.status_code, 200)
            self.assertEqual(self.http.post(self.ruta, headers=self.entrar("acme"),
                                            json={"permitir": True}).status_code, 200)

    def test_leads_mixtos(self):
        crm = self.api._crm()
        for key, source in [("oculto", None), ("entrante", "whatsapp_inbound"), ("publico", "duckduckgo")]:
            rec = crm.upsert("amigo", dict(key=key, company="acme", source=source))
            rec.update(notes="privada", last_reply="privada")
            crm.log("amigo", key, "reply", "privada")
        crm.save()
        for ruta in ["board", "leads", "leads/search?q=ac", "leads/publico"]:
            r = self.http.get("/api/" + ruta, params={"client": "amigo", "q": "ac"}, headers=self.admin)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIn("publico", r.text)
            for secreto in ["privada", "entrante", "oculto"]:
                self.assertNotIn(secreto, r.text)
        url = "/api/leads/oculto"
        self.assertEqual(self.http.get(url + "?client=amigo", headers=self.admin).status_code, 403)
        for sufijo in ["stage", "reply", "send"]:
            r = self.http.post(url + "/" + sufijo + "?client=amigo", headers=self.admin, json={"stage": "new"})
            self.assertEqual(r.status_code, 403)
        self.cambiar(True)
        self.assertIn("privada", self.http.get(url + "?client=amigo", headers=self.admin).text)
        self.assertEqual([r["key"] for r in privacidad.para_exportar(crm, self.memoria())], ["publico"])
        self.assertEqual([r["key"] for r in privacidad.Funciones(crm, self.memoria(), "amigo").list("amigo")],
                         ["publico"])

    def test_preguntas_aprobadas_tambien_son_texto_del_chat(self):
        from zero.attention import agregar_respuesta
        memory = self.memoria()
        memory.set_client_knowledge("amigo", agregar_respuesta("", "pregunta privada", "respuesta"))
        memory.save()
        for ruta in ("knowledge", "knowledge/versions", "onboarding/entrada"):
            r = self.http.request("POST" if "entrada" in ruta else "GET", "/api/" + ruta + "?client=amigo",
                                  headers=self.admin, json={})
            self.assertEqual(r.status_code, 403, r.text)
        self.cambiar(True)
        self.assertIn("pregunta privada", self.http.get("/api/knowledge?client=amigo", headers=self.admin).text)

    def test_expira_en_el_instante_configurado(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        reloj = Mock(return_value=100)
        with patch.object(privacidad, "time", SimpleNamespace(time=reloj)):
            self.cambiar(True)
            url = "/api/conversation?client=amigo&lead=oculto"
            reloj.return_value += 86400 * config.PRIVACIDAD_DIAS - 1
            self.assertIn("texto privado", self.http.get(url, headers=self.admin).text)
            reloj.return_value += 1
            self.assertEqual(self.http.get(url, headers=self.admin).status_code, 403)

    def test_sheets_temporal_no_toca_hoja_anterior(self):
        crm = self.api._crm()
        for key in ["oculto", "visible"]:
            crm.upsert("amigo", dict(key=key))
        crm.save()
        with patch.dict(os.environ, {"GOOGLE_SHEETS_ID": "acme"}), patch("zero.sheets.sync_all", return_value={}) as sync:
            r = self.http.post("/api/sheets/sync", headers=self.admin)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(sync.call_args.kwargs["title"], config.PRIVACIDAD_HOJA)
            self.assertNotEqual(config.PRIVACIDAD_HOJA, "Leads")
            self.assertEqual([p["key"] for p in sync.call_args.args[2]], ["visible"])

    def test_simulador_y_webhook(self):
        with patch.object(self.api, "_agents_whatsapp") as agentes:
            r = self.http.post("/api/whatsapp/simulate", headers=self.admin,
                               json={"message": "hola", "client": "amigo", "lead": {"key": "oculto"}})
            self.assertEqual(r.status_code, 403)
            agentes.assert_not_called()
        with patch("zero.whatsapp_web.verify_signature", return_value=True) as firma:
            self.assertEqual(self.http.post("/api/webhooks/whatsapp-web", json={}).status_code, 400)
            firma.assert_called_once()


class Direcciones(unittest.TestCase):
    def test_oculta_direcciones_y_conserva_las_cantidades(self):
        from zero import aprendiz, reportes
        for limpiar in (aprendiz.limpiar, lambda t: reportes.limpiar(t, [])):
            for t in ("Vivo en Los Aromos 1234, Maipú", "Es Los Aromos 1234, Maipú", "Av. Pajaritos 55 depto 4",
                      "mi dirección es los aromos 1234", "los aromos 1234, maipu", "en la florida 4567", "Maipú 345", "Manuel Montt #1200"):
                self.assertNotRegex(limpiar(t), r"\d{2}", t)
            for t in ("Para 20 m2 son 120 pastelones de Laja española.", "Son 48 bordes y 4 esquinas.",
                      "Atendemos de 9 a 18.", "La esquina ballena mide 50x40.", "Serían 48 bordes", "los bordes son 480", "los pastelones cuesta 2800",
                      "Laja 40x40 para el patio", "La piscina de 8x4 lleva 48 bordes"):
                self.assertEqual(limpiar(t), t)


class Registro(unittest.TestCase):
    def test_topes(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d, patch.object(config, "PRIVACIDAD_REGISTROS", 3):
            path = os.path.join(d, "temporal")
            privacidad.cambiar(path, "amigo", "acme", True)
            for i in range(6):
                privacidad.consultar(path, "amigo", revisar=str(i))
            registro = privacidad.consultar(path, "amigo", historial=True)["registro"]
            self.assertEqual([r["quien"] for r in registro], ["5", "4", "3"])

    def test_solo_el_destino_del_negocio_recibe_el_texto(self):
        with patch.dict(os.environ, {"ZEROAI_REVIEW_GROUP_ID": "acme@g.us"}):
            self.assertNotIn("privado", privacidad.destino("amigo", "acme@g.us", "privado"))
            self.assertEqual(privacidad.destino("amigo", "amigo@g.us", "privado"), "privado")

    def test_bitacora_y_aviso(self):
        mem = SessionMemory()
        mem.log("reply", client="amigo", lead="privado", text="privado", channel="whatsapp")
        self.assertNotIn("privado", str(mem.actions))
        self.assertNotIn("privado", privacidad.aviso("amigo", "privado"))
        self.assertEqual(privacidad.aviso("zeroai", "privado"), "privado")
