"""Al encender el PC, un mensaje no se pierde porque WhatsApp aún no conecta (2026-12-27)."""
import os
import sqlite3
import tempfile
import time
import unittest
from unittest import mock

from zero import whatsapp_web as web
from zero.agents import build_agents
from zero.crm import CRM
from zero.memory import SessionMemory
from zero.orchestrator import Zero

CUENTA = "56911111111"
CHAT = "56933333333@c.us"


class PuenteNoListoTest(unittest.TestCase):
    def setUp(self):
        self.memory = SessionMemory(None)
        self.memory.register_client("losetaschile", "STARTER")
        self.memory.set_client_agent_profile("losetaschile", {
            "whatsapp_number": CUENTA, "response_mode": "automatic"})
        self.zero = Zero(build_agents(mock=True), memory=self.memory, crm=CRM(None))
        self.zero._deliver = mock.Mock(return_value={"status": "sent", "via": "whatsapp_web"})

    def procesar(self, mensajes):
        return [self.zero.handle_inbound("56933333333", "Hola, necesito bordes", to_phone_id=CUENTA,
                                         whatsapp_chat_id=CHAT, whatsapp_message_id="m1")
                for _ in mensajes]

    def encolar_y_correr(self, estado):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        db = temp.name + "/eventos.sqlite3"
        web._inbox_stop.clear()
        self.addCleanup(web._inbox_stop.clear)

        def una_vez(mensajes):
            try:
                return self.procesar(mensajes)
            finally:
                web._inbox_stop.set()
        with mock.patch.dict(os.environ, {"WHATSAPP_WEB_EVENT_DB": db}), \
                mock.patch.object(web, "bridge_request", return_value=estado):
            web.claim_event("m1", {"id": "m1", "from": "56933333333", "chat_id": CHAT,
                                   "text": "Hola", "timestamp": time.time(), "to_phone_id": CUENTA})
            web._inbox_loop(una_vez)
        with sqlite3.connect(db) as conexion:
            return conexion.execute("SELECT status, attempts, not_before FROM received").fetchone()

    def test_sin_conexion_el_mensaje_vuelve_a_la_cola(self):
        estado, intentos, desde = self.encolar_y_correr({"state": "starting", "account": None})
        self.assertEqual((estado, intentos), ("pending", 1))
        self.assertGreater(desde, time.time())
        self.zero._deliver.assert_not_called()
        self.assertEqual(self.memory.list_knowledge_gaps("losetaschile"), [])

    def test_otro_numero_conectado_no_se_reintenta(self):
        estado, intentos, _ = self.encolar_y_correr({"state": "ready", "account": "56922222222"})
        self.assertEqual((estado, intentos), ("completed", 0))
        self.zero._deliver.assert_not_called()
        self.assertEqual(len(self.memory.list_knowledge_gaps("losetaschile")), 1)


if __name__ == "__main__":
    unittest.main()
