"""Sin puente ni modelos. Almacenes temporales y usuarios de prueba."""
from unittest import mock

from tests.test_conectar import Base
from zero import config, reportes, whatsapp_web
from zero.whatsapp_web import bridge_request as leer_puente


class Reportes(Base):
    def setUp(self):
        super().setUp()
        self.h = self.cliente()
        self.url = "/api/conectar/reportes?client=amigo"
        self.cuerpo = {"chat": "acme@lid", "mensaje": "salida", "comentario": "Avisar a Amigo por calle Acme 42"}
        m = self.memoria()
        m.clients["amigo"]["whatsapp_display_names"] = {"a": "Amigo"}
        reportes.registrar_envio(m, "amigo", "a", {
            "via": "whatsapp_web", "status": "sent", "partes": ["salida", "segunda"]})
        m.save()
        self.historial = [
            {"id": "primero", "body": "No compartir este turno", "fromMe": False},
            {"id": "pregunta", "body": "Acme, ¿hay plantas?", "fromMe": False},
            {"id": "salida", "body": "Amigo, mira https://acme.invalid/privado", "fromMe": True},
            {"id": "segunda", "body": "Más información", "fromMe": True},
            {"id": "manual", "body": "texto manual", "fromMe": True}]
        self.lectura = self.poner(mock.patch("api.whatsapp_web_messages", return_value={
            "chat": {"name": "Acme"}, "messages": self.historial}))
        self.poner(mock.patch("api._agents_whatsapp", side_effect=AssertionError("sin modelos")))

    def enviar(self, **extra):
        return self.http.post(self.url, headers=self.h, json={**self.cuerpo, **extra})

    def test_solo_el_fragmento_revisado(self):
        vista = self.enviar().json()
        self.assertEqual(vista, {"pregunta": "[oculto], ¿hay plantas?",
                                 "respuesta_mala": "[oculto], mira [oculto]",
                                 "respuesta_esperada": "Avisar a [oculto] por [oculto]"})
        self.assertEqual(reportes.lista("amigo"), [])
        self.assertEqual(self.enviar(confirmar=True, visto={}).status_code, 409)
        self.assertEqual(self.enviar(confirmar=True, visto=vista).status_code, 200)
        self.assertEqual(self.enviar(confirmar=True, visto=vista).status_code, 409)
        ruta = "/api/reportes?client=amigo"
        guardados = self.http.get(ruta, headers=self.admin).json()
        self.assertEqual([r["caso"] for r in guardados], [vista])
        self.assertFalse(guardados[0]["resuelto"])
        self.assertNotIn("acme", str(guardados).lower())
        resolver = "/api/reportes/" + guardados[0]["id"] + "/resolver?client="
        self.assertEqual(self.http.post(resolver + "amigo", headers=self.h).status_code, 403)
        self.assertEqual(self.http.post(resolver + "otro", headers=self.admin).status_code, 404)
        self.assertEqual(self.http.post(resolver + "amigo", headers=self.admin).status_code, 200)
        self.assertTrue(self.http.get(ruta, headers=self.admin).json()[0]["resuelto"])

    def test_aislamiento_y_manual(self):
        self.assertEqual(self.http.post(self.url.replace("amigo", "otro"), headers=self.h,
                                        json=self.cuerpo).status_code, 404)
        self.assertEqual(self.http.get("/api/reportes?client=amigo", headers=self.h).status_code, 403)
        self.assertEqual(self.enviar(mensaje="manual").status_code, 404)
        self.lectura.assert_not_called()
        r = self.http.get("/api/conectar/reportes/mensajes?client=amigo&chat=acme@lid", headers=self.h)
        self.assertEqual([m["id"] for m in r.json()["messages"] if m["reportable"]], ["salida", "segunda"])

    def test_cambio_despues_de_revisar_y_topes(self):
        vista = self.enviar(comentario="").json()
        self.historial[2]["body"] = "Otro texto"
        self.assertEqual(self.enviar(confirmar=True, visto=vista, comentario="").status_code, 409)
        largo = config.REPORTES["largo"]
        self.assertEqual(self.enviar(comentario="a" * (largo + 1)).status_code, 422)
        self.historial[2]["body"] = "a" * (largo + 1)
        vista = self.enviar().json()
        self.assertEqual(len(vista["respuesta_mala"]), largo)
        with mock.patch.dict(config.REPORTES, cantidad=0):
            self.assertEqual(self.enviar(confirmar=True, visto=vista).status_code, 409)
        self.assertEqual(reportes.lista("amigo"), [])

    def test_burbujas_confirmadas(self):
        self.puente.side_effect = [{"state": "ready", "account": "1"}, {"id": "a"}, {"id": "b"}]
        with mock.patch.object(whatsapp_web, "split_whatsapp_parts", return_value=["uno", "dos"]):
            entrega = whatsapp_web.WhatsAppWebSender().send({
                "to": "2", "whatsapp_from": "1", "client_id": "amigo", "body": "uno dos", "humanize": True})
        self.assertEqual(entrega["partes"], ["a", "b"])

    def test_datos_privados(self):
        for dato in ("+(" + "0" * 2 + ") " + "0 " * 9, "amigo" + "@" + "acme.invalid",
                     "www.acme.invalid/a", "acme.invalid/a", "Av. Acme 42", "Pje. Acme 42",
                     "Dirección: Acme 42", "ÁMIGO"):
            self.assertEqual(reportes.limpiar(dato, ["Amigo"]), "[oculto]", dato)


class Aviso(Base):
    def test_qr_en_la_bandeja_tambien_requiere_aviso(self):
        with mock.patch.object(whatsapp_web, "_bridge_request", return_value={"qr": "codigo"}):
            self.assertIsNone(leer_puente("/status", client_id="amigo")["qr"])
            self.assertEqual(leer_puente("/status", client_id="zeroai")["qr"], "codigo")
            self.aceptar_aviso(self.cliente())
            self.assertEqual(leer_puente("/status", client_id="amigo")["qr"], "codigo")

    def test_previo_versionado_y_sin_desconexion(self):
        h = self.cliente()
        url = "/api/conectar/aviso?client=amigo"
        for accion in ("iniciar", "numero"):
            r = self.http.post("/api/conectar/whatsapp/" + accion + "?client=amigo", headers=h)
            self.assertEqual(r.status_code, 409)
        self.puente.assert_not_called()
        datos = self.http.get(url, headers=h).json()
        self.assertIsNone(datos["fecha"])
        self.assertIn("Anthropic", datos["texto"])
        for cuerpo in ({"version": "anterior", "acepto": True},
                       {"version": datos["version"], "acepto": False}):
            self.assertEqual(self.http.post(url, headers=h, json=cuerpo).status_code, 409)
        self.assertEqual(self.http.get(url.replace("amigo", "otro"), headers=h).status_code, 404)
        self.aceptar_aviso(h)
        fecha = self.http.get(url, headers=h).json()["fecha"]
        self.assertTrue(fecha)
        self.aceptar_aviso(h)
        self.assertEqual(self.http.get(url, headers=h).json()["fecha"], fecha)
        m = self.memoria()
        perfil = {"whatsapp_number": "1", "response_mode": "automatic"}
        m.set_client_agent_profile("amigo", perfil)
        m.save()
        with mock.patch.dict(config.AVISO_DATOS, version="nueva"):
            self.assertIsNone(self.http.get(url, headers=h).json()["fecha"])
            self.assertEqual(self.memoria().get_client_agent_profile("amigo"), perfil)


class ConsentimientoTest(Base):
    def test_un_administrador_no_acepta_por_el_negocio(self):
        self.cliente()
        url = "/api/conectar/aviso?client=amigo"
        version = self.http.get(url, headers=self.admin).json()["version"]
        r = self.http.post(url, headers=self.admin, json={"version": version, "acepto": True})
        self.assertEqual(r.status_code, 403)
        self.assertIsNone(self.http.get(url, headers=self.admin).json()["fecha"])

