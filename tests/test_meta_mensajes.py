"""Messenger e Instagram: canal aparte de WhatsApp, apagado por defecto."""
import hashlib
import hmac
import io
import json
import os
import tempfile
import time
import unittest
import urllib.error
from unittest import mock

from fastapi.testclient import TestClient

import api
from zero import meta_mensajes as mm, whatsapp_web as web
from zero.channels import Outbox
from zero.client_integrations import secret_key
from zero.crm import CRM
from zero.memory import SessionMemory

C = "losetaschile"
PSID = "24001234567890123"
CHAT = f"messenger:{PSID}"


def payload(texto="Hola", mid="m1", *, eco=False, objeto="page", cuenta="PAG", **extra):
    a, b = (cuenta, PSID) if eco else (PSID, cuenta)
    mensaje = {"mid": mid, "text": texto, **({"is_echo": True} if eco else {}), **extra}
    return {"object": objeto, "entry": [{"id": cuenta, "messaging": [
        {"sender": {"id": a}, "recipient": {"id": b}, "timestamp": int(time.time() * 1000), "message": mensaje}]}]}


def leer(cuerpo):
    return mm.leer_eventos(cuerpo, [C, "otro"])


class Base(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.estado = os.path.join(carpeta.name, "state.json")
        self.env = {secret_key(C, "META_PAGE_ID"): "PAG", secret_key(C, "META_PAGE_TOKEN"): "tok",
                    secret_key(C, "META_IG_ID"): "IG", secret_key(C, "META_MENSAJES_ACTIVO"): "1",
                    "META_APP_SECRET": "secreto", "META_APP_ID": "999", "META_MENSAJES_VERIFY_TOKEN": "palabra",
                    "WHATSAPP_WEB_EVENT_DB": os.path.join(carpeta.name, "cola.sqlite3")}
        self.poner(mock.patch.dict(os.environ, self.env))
        self.aviso = self.poner(mock.patch("zero.alerts.notify_owner", return_value={"status": "sent"}))
        self.agente = self.poner(mock.patch("zero.losetas_agent.responder", return_value={"reply": "¿Qué medidas tiene?"}))
        memoria = SessionMemory(self.estado)
        memoria.register_client(C, "STARTER")
        memoria.set_client_agent_profile(C, {"whatsapp_number": "56911111111", "response_mode": "automatic"})
        memoria.save()
        self.crm = CRM(None)
        self.poner(mock.patch.object(api, "STATE_PATH", self.estado))
        self.conversar = mock.Mock(return_value={"reply": "Atendemos de 9 a 18.", "intent": "info"})
        self.salida = mock.Mock()
        self.salida.send.return_value = {"status": "sent", "ids": ["r1"], "error": None}

    def poner(self, parche):
        self.addCleanup(parche.stop)
        return parche.start()

    def memoria(self):
        return SessionMemory(self.estado)

    def atender(self, *args, **kw):
        eventos = leer(payload(*args, **kw))
        return mm.procesar(eventos[0], abrir_memoria=self.memoria, crm=self.crm, outbox=self.salida,
                           conversar=self.conversar)

    def huecos(self):
        return list((self.memoria().clients[C].get("knowledge_gaps") or {}).values())


class Recepcion(Base):
    def test_webhook_exige_firma_y_no_duplica(self):
        cliente, raw = TestClient(api.app), json.dumps(payload()).encode()
        firma = "sha256=" + hmac.new(b"secreto", raw, hashlib.sha256).hexdigest()
        url = "/api/webhooks/meta-mensajes"
        self.assertEqual(cliente.post(url, content=raw).status_code, 403)
        for esperado in (1, 0):
            res = cliente.post(url, content=raw, headers={"X-Hub-Signature-256": firma})
            self.assertEqual((res.status_code, res.json()), (200, {"received": esperado}))
        self.assertEqual(web._next_pending()["chat"], CHAT)

    def test_verificacion(self):
        cliente, url = TestClient(api.app), "/api/webhooks/meta-mensajes?hub.mode=subscribe&hub.challenge=42&hub.verify_token="
        self.assertEqual(cliente.get(url + "palabra").text, "42")
        self.assertEqual(cliente.get(url + "otra").status_code, 403)
        with mock.patch.dict(os.environ, {"META_MENSAJES_VERIFY_TOKEN": ""}):
            self.assertEqual(cliente.get(url).status_code, 403)

    def test_apagado_u_otra_pagina_no_entra(self):
        self.assertEqual(leer(payload(cuenta="AJENA")), [])
        with mock.patch.dict(os.environ, {secret_key(C, "META_MENSAJES_ACTIVO"): ""}):
            self.assertEqual(leer(payload()), [])

    def test_instagram_y_formas_raras(self):
        self.assertEqual(leer(payload(objeto="instagram", cuenta="IG"))[0]["chat"], f"instagram:{PSID}")
        for raro in (None, [], {"object": "page", "entry": [None, {"messaging": [None, {}, {"message": 3}]}]},
                     payload(is_deleted=True)):
            self.assertEqual(leer(raro), [])

    def test_mensaje_atrasado_por_reintento_de_meta_sigue_vigente(self):
        self.assertFalse(web._event_expired({"kind": mm.KIND, "timestamp": time.time() - 3600}, time.time()))
        self.assertTrue(web._event_expired({"timestamp": time.time() - 3600}, time.time()))


class Conversacion(Base):
    def test_responde_y_no_guarda_el_id_como_telefono(self):
        self.atender("Hola")
        enviado = self.salida.send.call_args.args[0]
        self.assertEqual((enviado["channel"], enviado["to"], enviado["body"]), ("messenger", PSID, "¿Qué medidas tiene?"))
        self.assertIsNone(self.crm.get(C, CHAT)["phone"])
        self.atender("6x3", "m2")
        self.assertEqual([t["text"] for t in self.agente.call_args.args[1]], ["Hola", "¿Qué medidas tiene?"])

    def test_eco_propio_no_pausa_y_el_del_equipo_si(self):
        self.atender("Hola")
        self.atender("¿Qué medidas tiene?", "r1", eco=True)
        self.atender("otra", "r2", eco=True, app_id=999)
        self.assertIsNone(self.memoria().get_whatsapp_handoff(C, CHAT))
        self.atender("Hola, soy Diego", "h1", eco=True, app_id=26390203743090)
        self.salida.send.reset_mock()
        self.atender("gracias", "m3")
        self.salida.send.assert_not_called()

    def test_el_equipo_contesta_mientras_se_redacta(self):
        def redacta(*a, **k):
            eco = leer(payload("Yo le respondo", "h1", eco=True))[0]
            web.claim_event(eco["id"], eco)
            return {"reply": "tarde"}
        self.agente.side_effect = redacta
        self.atender("Hola")
        self.salida.send.assert_not_called()

    def test_rafaga_responde_solo_al_ultimo(self):
        posterior = leer(payload("6x3", "m2"))[0]
        web.claim_event(posterior["id"], posterior)
        self.atender("Hola", "m1")
        self.agente.assert_not_called()

    def test_persona_y_archivo_pausan_y_avisan(self):
        for texto, extra in (("quiero hablar con una persona", {}),
                             (None, {"attachments": [{"type": "image", "payload": {"url": "x"}}]})):
            with self.subTest(texto=texto):
                self.setUp()
                self.atender(texto, **extra)
                self.salida.send.assert_not_called()
                self.agente.assert_not_called()
                self.assertTrue(self.memoria().get_whatsapp_handoff(C, CHAT))
                self.aviso.assert_called_once()
                self.assertEqual(len(self.huecos()), 1)

    def test_catalogo_se_deriva_al_whatsapp_sin_prometer_el_archivo(self):
        self.agente.return_value = {"reply": "Buenas tardes.\n\nLe dejo el catálogo por aquí.\n\n¿Qué medidas tiene?",
                                    "catalog_document": {"category": "bordes", "pricing": {}}}
        cuerpo = self.atender("info")["reply"]
        self.assertEqual(cuerpo, "Buenas tardes.\n\nEl Catálogo Bordes de Piscina se lo enviamos por WhatsApp: "
                                 "https://wa.me/56911111111\n\n¿Qué medidas tiene?")

    def test_presupuesto_va_al_equipo_y_no_al_cliente(self):
        quote = {"currency": "CLP", "total": 250000, "lines": [
            {"id": "b", "qty": 10, "name": "Borde Ballena", "unit_price": 25000, "subtotal": 250000}]}
        self.agente.return_value = {"reply": "Le preparo el presupuesto.", "quote": quote}
        self.atender("6x3 ballena, retiro")
        self.assertNotIn("250.000", self.salida.send.call_args.args[0]["body"])
        aviso = self.aviso.call_args.args[0]
        self.assertIn("250.000", aviso)
        self.assertIn("Canal: Messenger", aviso)
        self.assertNotIn("+0000", aviso)

    def test_sin_respuesta_falla_o_envio_caido_llegan_a_atencion(self):
        casos = (({"return_value": {"reply": "", "intent": "handoff", "review_reason": "tope"}}, "sent"),
                 ({"side_effect": RuntimeError("x")}, "sent"), ({}, "error"))
        for agente, envio in casos:
            with self.subTest(agente=agente, envio=envio):
                self.setUp()
                self.agente.configure_mock(**agente)
                self.salida.send.return_value = {"status": envio, "ids": [], "error": "caído"}
                self.assertTrue(self.atender("cuánto vale")["matched"])
                self.assertEqual(len(self.huecos()), 1)
                self.aviso.assert_called_once()


class Envio(Base):
    def test_parte_en_bytes_sin_perder_texto(self):
        partes = mm.partir("ñandú " * 400, 1000)
        self.assertTrue(all(len(p.encode()) <= 1000 for p in partes))
        self.assertEqual(" ".join(partes).split(), ["ñandú"] * 400)
        self.assertEqual("".join(mm.partir("ñ" * 900, 1000)), "ñ" * 900)

    def test_corte_a_medias_no_se_reintenta(self):
        caja = Outbox({"email": mock.Mock()}, tenant_scope=True, retry_attempts=3, retry_delay=0)
        ok = mock.MagicMock()
        ok.__enter__.return_value = io.StringIO('{"message_id": "r1"}')
        error = urllib.error.HTTPError("u", 400, "x", {}, io.BytesIO(b'{"error": {"message": "fuera de ventana"}}'))
        with mock.patch("urllib.request.urlopen", side_effect=[ok, error]) as red:
            res = caja.send({"client_id": C, "channel": "instagram", "to": PSID, "body": "a " * 700})
        self.assertEqual((res["status"], res["ids"], red.call_count), ("error", ["r1"], 2))
        self.assertIn("fuera de ventana", res["error"])
        self.assertTrue(red.call_args.args[0].full_url.endswith("/PAG/messages"))

    def test_en_vivo_sin_credenciales_no_finge(self):
        caja = Outbox(require_configured=True, tenant_scope=True)
        self.assertEqual(caja.send({"client_id": "otro", "channel": "messenger", "to": "1", "body": "x"})["status"], "error")

    def test_la_cola_de_whatsapp_llama_a_este_camino(self):
        evento = leer(payload())[0]
        with mock.patch.object(api, "make_crm", return_value=self.crm), \
             mock.patch.object(api, "make_memory", side_effect=lambda *_: self.memoria()), \
             mock.patch.object(api, "_agents_whatsapp", return_value=({}, "live")), \
             mock.patch.object(api, "make_outbox", return_value=self.salida):
            self.assertTrue(api._process_inbound_messages([evento])[0]["delivery"]["status"] == "sent")


class OtroNegocio(Base):
    """Un negocio sin agente a medida usa el agente general, con sus mismos frenos."""

    def setUp(self):
        super().setUp()
        self.poner(mock.patch.dict(os.environ, {
            secret_key("otro", "META_PAGE_ID"): "PAG2", secret_key("otro", "META_PAGE_TOKEN"): "tok2",
            secret_key("otro", "META_MENSAJES_ACTIVO"): "1"}))
        self.admitir = self.poner(mock.patch("zero.planes.admitir", return_value=None))
        self.devolver = self.poner(mock.patch("zero.planes.devolver_prepago"))
        memoria = self.memoria()
        memoria.register_client("otro", "STARTER")
        memoria.save()

    def test_responde_con_su_agente_y_controla_su_tope(self):
        self.atender("¿Horario?", cuenta="PAG2")
        self.agente.assert_not_called()
        self.assertEqual(self.salida.send.call_args.args[0]["client_id"], "otro")
        self.assertEqual(self.salida.send.call_args.args[0]["body"], "Atendemos de 9 a 18.")
        self.assertTrue(self.admitir.call_args.kwargs["controlar_tope"])
        self.assertIsNone(self.crm.get(C, CHAT))

    def test_derivar_avisa_al_cliente_devuelve_saldo_y_pausa(self):
        self.conversar.return_value = {"reply": "", "intent": "handoff", "gap_reason": "no está en la ficha"}
        self.atender("¿Tienen garantía?", cuenta="PAG2")
        self.assertIn("persona del equipo", self.salida.send.call_args.args[0]["body"])
        self.devolver.assert_called_once()
        self.assertTrue(self.memoria().get_whatsapp_handoff("otro", CHAT))
        self.assertNotIn("garantía", self.aviso.call_args.args[0])   # privacidad: ASXUM no lee el chat

    def test_aprendiz_no_envia_sin_aprobacion(self):
        memoria = self.memoria()
        memoria.set_client_agent_profile("otro", {"response_mode": "aprendiz"})
        memoria.save()
        self.atender("Hola", cuenta="PAG2")
        self.conversar.assert_not_called()
        self.salida.send.assert_not_called()

    def test_optout_bloquea(self):
        self.conversar.return_value = {"reply": "Entendido.", "intent": "optout"}
        self.atender("no me interesa", cuenta="PAG2")
        self.assertTrue(self.crm.is_blocked("otro", CHAT))


class Panel(Base):
    def test_solo_enciende_con_todo_listo(self):
        cuerpo = api.IntegrationCredentials(values={"META_MENSAJES_ACTIVO": "1"})
        def intento(ficha="Vendemos bordes", modo="automatic", **quitar):
            memoria = self.memoria()
            memoria.set_client_knowledge(C, ficha)
            memoria.set_client_agent_profile(C, {"response_mode": modo})
            memoria.save()
            with mock.patch.dict(os.environ, quitar):
                return api.set_client_integration(C, "meta_mensajes", cuerpo)
        with mock.patch("zero.client_integrations.save_credentials", return_value=True) as guardar:
            for caso in ({"ficha": ""}, {"modo": "manual"}, {"modo": "aprendiz"}, {"META_MENSAJES_VERIFY_TOKEN": ""},
                         {secret_key(C, "META_PAGE_TOKEN"): ""}):
                with self.subTest(caso=caso), self.assertRaises(api.HTTPException) as error:
                    intento(**caso)
                self.assertEqual(error.exception.status_code, 409)
            guardar.assert_not_called()
            intento()
            guardar.assert_called_once()


if __name__ == "__main__":
    unittest.main()
