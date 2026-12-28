"""El proveedor se elige por mensaje, incluso si el lote mezcla negocios."""
import unittest
from unittest import mock

from tests.test_saldo import SaldoBase
from zero import config, consumo, saldo
from zero.crm import CRM
from zero.orchestrator import Zero

try:
    import api
except ImportError:
    api = None


@unittest.skipIf(api is None, "falta FastAPI")
class SinClaude(SaldoBase):
    def setUp(self):
        super().setUp()
        self.con_saldo(n=1)
        self.claude = mock.Mock(model="claude")
        self.nube = mock.Mock()
        self.nube.complete.return_value = "respaldo"
        self.alerta = self.enterContext(mock.patch("zero.alerts.notify_owner"))
        self.enterContext(mock.patch.object(api, "_whatsapp_cloud_backend", return_value=self.nube))
        self.enterContext(mock.patch("zero.backends.LocalBackend.complete", side_effect=AssertionError()))
        self.memory.set_client_agent_profile("amigo", {"whatsapp_number": "1", "response_mode": "automatic"})

    def motor(self, claude):
        with mock.patch.object(api, "_whatsapp_anthropic_backend", return_value=claude):
            agentes, _ = api._agents_whatsapp()
        z = Zero(agentes, memory=self.memory, crm=CRM(None))
        z._deliver = mock.Mock(return_value={"status": "sent", "via": "whatsapp_web"})
        z._notify_review_group = mock.Mock()
        return z

    def recibir(self, z):
        return z.handle_inbound("2", "¿Qué variedades tienen?", to_phone_id="1", whatsapp_chat_id="acme@lid")

    def verificar_derivacion(self, z):
        res = self.recibir(z)
        self.assertEqual(res["intent"], "handoff")
        self.assertTrue(res["manual_review"])
        self.assertIn(z._deliver.call_args.args[3]["body"], config.WHATSAPP_DERIVACION_NOTICES)
        z._notify_review_group.assert_called_once()
        self.assertTrue(self.memory.get_whatsapp_handoff("amigo", "acme@lid"))
        self.nube.complete.assert_not_called()
        self.assertEqual(saldo.estado("amigo")["disponibles"], 1)

    def test_sin_saldo_no_reintenta_y_no_expone_chat(self):
        self.claude.complete.side_effect = RuntimeError("credit balance is too low: dato privado")
        self.verificar_derivacion(self.motor(self.claude))
        self.claude.complete.assert_called_once()
        self.alerta.assert_called_once_with(config.WHATSAPP_SALDO_AGOTADO, kind="whatsapp_claude_sin_saldo")
        self.assertNotIn("privado", str(self.alerta.call_args))

    def test_limite_de_gasto_no_es_un_limite_temporal(self):
        error = RuntimeError("spend limit")
        error.status_code = 429
        self.claude.complete.side_effect = error
        self.verificar_derivacion(self.motor(self.claude))
        self.claude.complete.assert_called_once()
        self.alerta.assert_called_once_with(config.WHATSAPP_SALDO_AGOTADO, kind="whatsapp_claude_sin_saldo")

    def test_sin_clave(self):
        self.verificar_derivacion(self.motor(None))
        self.alerta.assert_not_called()

    def test_falla_persistente_reintenta(self):
        self.claude.complete.side_effect = TimeoutError()
        self.verificar_derivacion(self.motor(self.claude))
        self.assertEqual(self.claude.complete.call_count, 2)
        self.alerta.assert_not_called()

    def test_recuperacion(self):
        self.claude.complete.side_effect = [TimeoutError(), '{"reply":"Tenemos helechos.","intent":"general"}']
        res = self.recibir(self.motor(self.claude))
        self.assertIn("helechos", res["reply"])
        self.assertEqual(saldo.estado("amigo")["disponibles"], 0)
        self.nube.complete.assert_not_called()
        self.alerta.assert_not_called()

    def test_mismo_lote_respeta_excepciones(self):
        self.claude.complete.side_effect = TimeoutError()
        backend = self.motor(self.claude).agents["CONCIERGE"].backend
        for cliente in ("losetaschile", "amigo", "zeroai"):
            with consumo.a_nombre_de(cliente):
                if cliente == "amigo":
                    with self.assertRaises(RuntimeError):
                        backend.complete("", "", "")
                else:
                    self.assertEqual(backend.complete("", "", ""), "respaldo")
        self.assertEqual(self.nube.complete.call_count, 2)
