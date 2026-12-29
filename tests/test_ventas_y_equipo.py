"""Pronóstico por etapa, cuentas en Equipo, motor gratuito y nombres. Sin red."""
import io
import json
import os
import tempfile
import unittest
import urllib.error
from types import SimpleNamespace
from unittest import mock

from fastapi import BackgroundTasks, HTTPException

import api
from scripts.recuperar_nombres import encontrar
from zero import auth, config, runs
from zero.agents import build_agents
from zero.backends import MotorCaido, PanelBackend
from zero.crm import CRM
from zero.discovery import DuckDuckGoSource, SourceUnavailable
from zero.forecast import from_counts
from zero.memory import SessionMemory as Memory

ADMIN = SimpleNamespace(state=SimpleNamespace(auth=None))


class Pronostico(unittest.TestCase):
    def test_cada_contacto_parte_de_su_etapa(self):
        f = from_counts({"nurturing": 100, "replied": 100, "meeting": 4, "won": 5, "lost": 2})
        r = config.FORECAST_RATES
        reuniones = (100 * r["reply_rate"] + 100) * r["meeting_rate"]
        self.assertAlmostEqual(f["projection"]["expected_replies"], 100 * r["reply_rate"], places=1)
        self.assertAlmostEqual(f["projection"]["expected_meetings"], reuniones, places=1)
        self.assertAlmostEqual(f["projection"]["expected_wins"], (reuniones + 4) * r["win_rate"], places=2)
        self.assertEqual((f["inputs"]["open"], f["inputs"]["won"]), (204, 5))

    def test_respondieron_sin_contactados_no_es_vacio(self):
        """El caso real: 96 respuestas y 0 en «contactado» se mostraba sin nada que proyectar."""
        f = from_counts({"replied": 96, "won": 5})
        self.assertEqual(f["inputs"]["open"], 96)
        self.assertGreater(f["projection"]["expected_wins"], 0)

    def test_cerrados_no_se_proyectan(self):
        self.assertEqual(from_counts({"won": 9, "lost": 9})["projection"]["expected_wins"], 0)
        self.assertEqual(from_counts({})["inputs"]["total"], 0)

    def test_el_endpoint_no_llama_a_ningun_motor_ni_escribe(self):
        crm = mock.Mock(**{"counts.return_value": {"replied": 3}})
        with mock.patch.object(api, "make_crm", return_value=crm), \
             mock.patch.object(api, "make_memory") as memoria, \
             mock.patch.object(api, "_agents_best") as motor:
            out = api.forecast("x")
        motor.assert_not_called()
        memoria.assert_not_called()
        crm.save.assert_not_called()
        self.assertEqual(out["mode"], "base_rates")


class Equipo(unittest.TestCase):
    USERS = {"ana": {"salt": "SAL", "hash": "HASH", "role": "admin", "google_email": "a@example.test"},
             "bruno": {"salt": "SAL", "hash": "HASH", "role": "cliente", "clients": ["x"]},
             "raro": {"salt": "SAL", "hash": "HASH", "role": 7}}

    def _team(self, nube, env):
        with mock.patch.object(auth, "_load_users", return_value=self.USERS), \
             mock.patch.object(auth, "fetch_supabase_users", return_value=nube) as consulta, \
             mock.patch.object(api, "_crm", return_value=mock.Mock(**{"counts.return_value": {}})), \
             mock.patch.dict(os.environ, env):
            return api.team(), consulta

    def test_cuentas_locales_visibles_con_la_nube_caida_y_sin_secretos(self):
        out, _ = self._team(None, {"SUPABASE_URL": "https://x", "SUPABASE_KEY": "k"})
        self.assertEqual([u["username"] for u in out["users"]], ["ana", "bruno", "raro"])
        self.assertTrue(all(u["local"] for u in out["users"]))
        self.assertEqual(out["users"][1]["clients"], ["x"])
        self.assertIsNone(out["users"][2]["role"])
        self.assertFalse(out["cloud_ok"])
        self.assertNotIn("HASH", json.dumps(out))
        self.assertNotIn("SAL", json.dumps(out))

    def test_nube_vacia_no_es_nube_caida(self):
        out, _ = self._team([], {"SUPABASE_URL": "https://x", "SUPABASE_KEY": "k"})
        self.assertTrue(out["cloud_ok"])

    def test_sin_nube_configurada_no_se_consulta(self):
        out, consulta = self._team([], {"SUPABASE_URL": "", "SUPABASE_KEY": ""})
        consulta.assert_not_called()
        self.assertFalse(out["configured"])
        self.assertEqual(len(out["users"]), 3)


class MotorPanel(unittest.TestCase):
    def _http(self, code, retry=None):
        headers = {"retry-after": retry} if retry else {}
        return urllib.error.HTTPError("http://x", code, "x", headers, io.BytesIO(b""))

    def _ok(self):
        r = mock.MagicMock()
        r.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"{}"}}]}'
        return r

    def _backend(self, **kw):
        return PanelBackend(model="m", base_url="https://x/v1", api_key="k", **kw)

    def test_modelo_distinto_a_los_de_whatsapp(self):
        nube = config.WHATSAPP_ENGINE["cloud"]
        self.assertNotIn(config.PANEL_ENGINE["model"], (nube["model"], nube["backup_model"]))

    def test_espera_el_cupo_por_minuto_y_reintenta(self):
        with mock.patch("urllib.request.urlopen", side_effect=[self._http(429, "12"), self._ok()]), \
             mock.patch("zero.backends.time.sleep") as dormir:
            self.assertEqual(self._backend(retries=2, max_wait=65).complete("s", "u", "x"), "{}")
        dormir.assert_called_once_with(12.0)

    def test_no_espera_el_cupo_del_dia_ni_otros_errores(self):
        for error in (self._http(429, "3600"), self._http(500)):
            with mock.patch("urllib.request.urlopen", side_effect=[error]), \
                 mock.patch("zero.backends.time.sleep") as dormir, self.assertRaises(MotorCaido):
                self._backend(retries=2, max_wait=65).complete("s", "u", "x")
            dormir.assert_not_called()

    def test_el_error_se_entiende_y_no_muestra_la_direccion(self):
        for code, kind in ((429, "panel_quota"), (413, "panel_quota"), (500, "panel_down")):
            with mock.patch("urllib.request.urlopen", side_effect=[self._http(code)]), \
                 self.assertRaises(MotorCaido) as e:
                self._backend().complete("s", "u", "x")
            self.assertEqual(e.exception.kind, kind)
            self.assertNotIn("http", str(e.exception).lower())

    def test_groq_no_salta_a_un_motor_de_pago(self):
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "", "OPENAI_API_KEY": "k"}), \
             mock.patch.object(api, "_agents_best") as best, self.assertRaises(HTTPException) as e:
            api._pipeline_agents("groq")
        self.assertEqual(e.exception.status_code, 503)
        best.assert_not_called()

    def test_el_correo_tampoco(self):
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "", "OPENAI_API_KEY": "k", "ZERO_PIPELINE_MOCK_OK": ""}), \
             mock.patch.object(api, "_agents_best") as best, self.assertRaises(HTTPException) as e:
            api._agents_panel()
        self.assertEqual(e.exception.status_code, 503)
        best.assert_not_called()


class Buscador(unittest.TestCase):
    def test_bloqueo_y_caida_no_son_cero_resultados(self):
        fuente = DuckDuckGoSource()
        for pagina in ('<div class="anomaly-modal__title">', None):
            with mock.patch.object(fuente, "_get", return_value=pagina), \
                 self.assertRaises(SourceUnavailable):
                fuente.search_leads("x", 3, ["email"])
        with mock.patch.object(fuente, "_get", return_value="<html>sin resultados</html>"):
            self.assertEqual(fuente.search_leads("x", 3, ["email"]), [])

    def test_la_corrida_muestra_el_motivo_y_no_llama_a_la_ia(self):
        fuente = mock.Mock(**{"search_leads.side_effect": SourceUnavailable("bloqueado")})
        motor = mock.Mock()
        with tempfile.TemporaryDirectory() as d, \
             mock.patch.object(api, "_pipeline_agents",
                               return_value=(build_agents(backend=motor, source=fuente), "live")), \
             mock.patch.object(api, "make_crm", return_value=CRM(f"{d}/crm.json")), \
             mock.patch.object(api, "make_memory", return_value=Memory(f"{d}/state.json")):
            tareas = BackgroundTasks()
            r = api.start_pipeline(api.RunRequest(client="x", query="q", provider="groq"), tareas, ADMIN)
            tareas.tasks[0].func()
        corrida = runs.progreso(r["run"])
        self.assertEqual((corrida["estado"], corrida["error"]), ("error", "bloqueado"))
        motor.complete.assert_not_called()


class Calificacion(unittest.TestCase):
    def _correr(self, respuesta):
        fuente = mock.Mock(**{"search_leads.return_value": [
            {"company": "Uno", "email": "a@uno.example", "channel": "email", "activity": "piscinas"}]})
        motor = mock.Mock(**{"complete.return_value": json.dumps(respuesta)})
        crm = CRM()
        with tempfile.TemporaryDirectory() as d:
            out = api.Zero(build_agents(backend=motor, source=fuente), memory=Memory(f"{d}/s.json"),
                           crm=crm).run_pipeline("x", "GROWTH", "q", write_outreach=False)
        return out, crm, motor

    def test_no_se_mandan_campos_vacios_al_modelo(self):
        out, crm, motor = self._correr({"status": "done", "result": {"leads": [
            {"company": "Uno", "score": 80, "icp_reasons": ["encaja"]}]}})
        self.assertNotIn('"score"', motor.complete.call_args.args[1])
        self.assertEqual(crm.list("x")[0]["score"], 80)

    def test_si_falla_la_redaccion_se_guardan_los_calificados_y_se_dice(self):
        fuente = mock.Mock(**{"search_leads.return_value": [
            {"company": "Uno", "email": "a@uno.example", "channel": "email", "role": "Gerente"}]})
        motor = mock.Mock(**{"complete.side_effect": [
            json.dumps({"status": "done", "result": {"leads": [{"company": "Uno", "score": 90}]}}),
            MotorCaido("panel_quota")]})
        crm = CRM()
        with tempfile.TemporaryDirectory() as d:
            out = api.Zero(build_agents(backend=motor, source=fuente), memory=Memory(f"{d}/s.json"),
                           crm=crm).run_pipeline("x", "GROWTH", "q", auto_send=False)
        self.assertIn("cupo gratuito", out["outreach_error"])
        self.assertEqual(crm.list("x")[0]["stage"], "qualified")

    def test_respuesta_sin_puntajes_es_falla_y_no_descarta(self):
        out, crm, _ = self._correr({"status": "done", "result": {"leads": [{"company": "Uno"}]}})
        self.assertEqual(out["error"], "qualify")
        self.assertEqual(crm.list("x"), [])


class Correo(unittest.TestCase):
    def _generar(self, icp=None, zero=None, **body):
        memoria = mock.Mock(clients={"losetaschile": {}}, **{"get_client_icp.return_value": icp})
        with mock.patch.object(api, "make_memory", return_value=memoria), \
             mock.patch.object(api, "_agents_panel", return_value=({}, "live")), \
             mock.patch.object(api, "Zero", return_value=zero):
            return api.pitch_generate(ADMIN, api.PitchGen(client="losetaschile", **body))

    def test_vende_lo_del_negocio_y_no_leads(self):
        z = mock.Mock(**{"write_pitch.return_value": {"subject": "a", "body": "b"}})
        self.assertEqual(self._generar(zero=z, offer="bordes de piscina")["mode"], "live")
        self.assertEqual(z.write_pitch.call_args.kwargs["seller"],
                         {"name": "Pooledge", "offer": "bordes de piscina"})

    def test_sin_oferta_pide_escribirla(self):
        with self.assertRaises(HTTPException) as e:
            self._generar()
        self.assertEqual(e.exception.status_code, 400)

    def test_si_el_motor_falla_lo_dice_y_no_inventa(self):
        z = mock.Mock(**{"write_pitch.return_value": {"subject": "", "body": ""}})
        with mock.patch.object(api, "_mock_permitido", return_value=False), \
             self.assertRaises(HTTPException) as e:
            self._generar(zero=z, offer="algo")
        self.assertEqual(e.exception.status_code, 503)


class Nombres(unittest.TestCase):
    def test_usa_presupuesto_o_caso_y_respeta_los_existentes(self):
        leads = [{"key": "1"}, {"key": "2", "name": ""}, {"key": "3", "name": "Ya Tiene"},
                 {"key": "4"}, {"key": "5"}]
        presupuesto = "*Cliente*\nAna Prueba\n+56 9 0000 0001"
        datos = {
            "conversations": {"1": [{"role": "agent", "text": presupuesto}],
                              "3": [{"role": "agent", "text": presupuesto}],
                              "4": [{"role": "lead", "text": presupuesto}]},
            "knowledge_gaps": {"q": {"esperando": [{"lead_key": "2", "contacto": "Bruno"},
                                                   {"lead_key": "5", "contacto": "56900000001"}]}},
        }
        self.assertEqual(encontrar(leads, datos), {"1": "Ana Prueba", "2": "Bruno"})


if __name__ == "__main__":
    unittest.main()
