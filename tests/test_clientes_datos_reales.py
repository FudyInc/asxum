"""Clientes: una búsqueda larga no pisa lo guardado mientras corría, no cambia el plan, y el
nombre y el ingreso mensual son los que de verdad se registraron."""
import os
import tempfile
import unittest
from unittest import mock

try:
    import api
except ImportError:  # FastAPI es opcional en el núcleo
    api = None

from zero.agents import build_agents
from zero.client_data import client_data
from zero.crm import CRM
from zero.memory import SessionMemory
from zero.onboarding import checklist
from zero.orchestrator import Zero
from zero.persistence import fusionar


class Fusion(unittest.TestCase):
    def test_solo_aplica_lo_propio(self):
        base = {"a": {"x": 1, "y": 1}, "l": [1, 2], "borro": 1, "otro_borra": 1}
        mia = {"a": {"x": 2, "y": 1}, "l": [1, 2, 3], "otro_borra": 1, "nuevo": 5}
        actual = {"a": {"x": 1, "y": 9}, "l": [1, 2, 7], "borro": 1, "ajeno": 8}
        self.assertEqual(fusionar(base, mia, actual),
                         {"a": {"x": 2, "y": 9}, "l": [1, 2, 7, 3], "nuevo": 5, "ajeno": 8})

    def test_sin_escrituras_ajenas_queda_igual(self):
        mia = {"l": [1, 1, 2], "d": {"k": None}}
        self.assertEqual(fusionar({"l": [1]}, mia, mia), mia)


class BusquedaLarga(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.estado, self.crm = (os.path.join(tmp.name, n) for n in ("state.json", "crm.json"))
        m = SessionMemory(self.estado)
        m.register_client("acme", "SCALE")
        m.save()

    def correr(self, durante=lambda: None, cliente="acme", **kw):
        hecho = []

        def avance(**d):
            if d.get("fase") == "calificando" and not hecho:
                hecho.append(1)
                durante()
        z = Zero(build_agents(mock=True), memory=SessionMemory(self.estado), crm=CRM(self.crm))
        return z.run_pipeline(cliente, "GROWTH", "fintech", count=4, auto_send=False,
                              on_progress=avance, **kw)

    def test_no_pisa_lo_que_otro_guardo_mientras_corria(self):
        def durante():
            m, c = SessionMemory(self.estado), CRM(self.crm)
            m.register_client("nuevo", "STARTER")
            m.register_client("acme", "ENTERPRISE")
            m.set_client_knowledge("acme", "ficha nueva")
            m.log("ajena", client="nuevo")
            m.save()
            c.upsert("nuevo", {"company": "Ajena", "email": "a@ajena.cl"})
            c.save()
        out = self.correr(durante)
        self.assertNotIn("error", out)
        m, c = SessionMemory(self.estado), CRM(self.crm)
        self.assertEqual(m.clients["nuevo"]["tier"], "STARTER")
        self.assertEqual(m.clients["acme"]["tier"], "ENTERPRISE")
        self.assertIn("ficha nueva", m.get_client_knowledge("acme"))
        self.assertEqual(m.clients["acme"]["stage"], "delivered")
        acciones = [a["action"] for a in m.actions]
        self.assertIn("ajena", acciones)
        self.assertEqual(acciones.count("delivered"), 1)
        self.assertEqual(set(c.client_ids()), {"acme", "nuevo"})

    def test_una_corrida_fallida_tampoco_pisa(self):
        def durante():
            m = SessionMemory(self.estado)
            m.register_client("nuevo", "STARTER")
            m.save()
        with mock.patch("zero.orchestrator._merge_qualifier_scores",
                        side_effect=lambda leads, _: [setattr(l, "score", None) or l for l in leads]):
            self.assertEqual(self.correr(durante)["error"], "qualify")
        m = SessionMemory(self.estado)
        self.assertIn("nuevo", m.clients)
        self.assertEqual(m.clients["acme"]["stage"], "error:qualify")

    def test_no_cambia_el_plan_registrado(self):
        self.correr()
        self.assertEqual(SessionMemory(self.estado).clients["acme"]["tier"], "SCALE")

    def test_no_retrocede_un_lead_que_alguien_cerro_mientras_corria(self):
        self.correr()
        c = CRM(self.crm)
        rid, rec = next((k, r) for k, r in c.leads.items() if r["stage"] == "qualified")
        rec["stage"] = "new"
        c.save()

        def durante():
            d = CRM(self.crm)
            d.set_stage("acme", rec["key"], "lost")
            d.save()
        self.correr(durante)
        self.assertEqual(CRM(self.crm).leads[rid]["stage"], "lost")

    def test_un_negocio_con_ficha_pero_sin_plan_queda_con_el_pedido(self):
        m = SessionMemory(self.estado)
        m.set_client_meta("sinplan", {})
        m.save()
        self.correr(cliente="sinplan")
        self.assertEqual(SessionMemory(self.estado).clients["sinplan"]["tier"], "GROWTH")

    def test_un_cliente_nuevo_si_queda_con_el_plan_pedido(self):
        self.correr(cliente="recien")
        self.assertEqual(SessionMemory(self.estado).clients["recien"]["tier"], "GROWTH")


@unittest.skipIf(api is None, "requiere FastAPI")
class ClientesApi(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.estado = os.path.join(tmp.name, "state.json")
        crm = os.path.join(tmp.name, "crm.json")
        for p in (mock.patch.object(api, "STATE_PATH", self.estado), mock.patch.object(api, "CRM_PATH", crm),
                  mock.patch.object(api, "make_memory", lambda path, **_: SessionMemory(path)),
                  mock.patch.object(api, "_crm", lambda: CRM(crm))):
            p.start()
            self.addCleanup(p.stop)

    def alta(self, cid, nombre=None, tier="GROWTH"):
        api.set_plan(cid, api.PlanChange(tier=tier, nombre=nombre))

    def datos(self, cid, **kw):
        return api.set_datos_negocio(cid, api.DatosNegocio(**kw))

    def cuentas(self):
        out = api.accounts()
        return {a["client"]: a for a in out["accounts"]}, out["mrr_clp"]

    def test_el_nombre_real_llega_al_panel_y_a_los_presupuestos(self):
        self.alta("penalolenpisos", "  Peñalolén \n Pisos ")
        m = SessionMemory(self.estado)
        self.assertEqual(client_data(m, "penalolenpisos").rules()["display_name"], "Peñalolén Pisos")
        with mock.patch.object(api, "_client_scope", return_value=None):
            self.assertEqual(api.clients(None)["labels"]["penalolenpisos"], "Peñalolén Pisos")
        self.datos("penalolenpisos", nombre="Pisos Ñuñoa")
        self.alta("penalolenpisos", tier="SCALE")   # cambiar el plan conserva el nombre
        self.assertEqual(client_data(SessionMemory(self.estado), "penalolenpisos").rules()["display_name"],
                         "Pisos Ñuñoa")

    def test_nombres_fijos_e_invalidos(self):
        self.alta("losetaschile", "Otro")
        self.assertEqual(client_data(SessionMemory(self.estado), "losetaschile").rules()["display_name"], "Pooledge")
        for cid, kw, codigo in (("losetaschile", {"nombre": "Otro"}, 409), ("nadie", {"nombre": "X"}, 404),
                                ("losetaschile", {"pago_mensual_clp": -1}, 400), ("nadie", {"nombre": "  "}, 400),
                                ("nadie", {"nombre": "a" * 81}, 400)):
            with self.subTest(kw), self.assertRaises(api.HTTPException) as e:
                self.datos(cid, **kw)
            self.assertEqual(e.exception.status_code, codigo)

    def test_la_pagina_web_solo_acepta_enlaces_seguros(self):
        self.alta("a")
        self.datos("a", sitio_web="negocio.cl")
        self.assertEqual(self.cuentas()[0]["a"]["sitio_web"], "https://negocio.cl")
        for malo in ("javascript://x.cl/%0aalert(1)", "javascript:alert(1)", "https://", "http://[", "https://u:p@x.cl", "a b.cl"):
            with self.subTest(malo), self.assertRaises(api.HTTPException):
                self.datos("a", sitio_web=malo)
        self.datos("a", sitio_web="")
        self.assertEqual(self.cuentas()[0]["a"]["sitio_web"], "")

    def test_el_ingreso_suma_solo_pagos_registrados(self):
        for c in ("a", "b", "zeroai"):
            self.alta(c, tier="SCALE")
        m = SessionMemory(self.estado)
        m.set_client_meta("sinplan", {})
        m.save()
        cuentas, mrr = self.cuentas()
        self.assertEqual(mrr, 0)
        self.assertIsNone(cuentas["sinplan"]["tier"])
        self.datos("a", pago_mensual_clp=79_000)
        self.datos("sinplan", pago_mensual_clp=450_000)
        self.datos("zeroai", pago_mensual_clp=1_000)   # la agencia no se paga a sí misma
        self.assertEqual(self.cuentas()[1], 529_000)
        self.datos("a", pago_mensual_clp=0)
        self.assertEqual(self.cuentas()[1], 450_000)


class EstadoDelAgente(unittest.TestCase):
    def test_el_alta_informa_modo_y_saldo(self):
        m = SessionMemory(None)
        m.register_client("acme", "GROWTH")
        r = checklist(m, "acme", True)
        self.assertEqual((r["modo"], r["sin_saldo"]), ("automatic", False))
        m.set_client_agent_profile("acme", {"response_mode": "manual"})
        with mock.patch("zero.saldo.es_prepago", return_value=True), \
                mock.patch("zero.saldo.estado", return_value={"disponibles": 0}):
            r = checklist(m, "acme", True)
        self.assertEqual((r["modo"], r["sin_saldo"]), ("manual", True))


if __name__ == "__main__":
    unittest.main()
