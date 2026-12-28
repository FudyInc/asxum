"""Plantilla de fábrica: hereda productos y fórmulas, nunca cómo atiende otro negocio."""
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.test_conectar import Base
from zero import config, fabrica
from zero.contracts import AgentResponse
from zero.losetas_agent import INSTRUCCIONES
from zero.losetas_calculo import calcular_bordes
from zero.memory import SessionMemory
from zero.orchestrator import Zero


def chat(*textos):
    return [{"role": "lead" if i % 2 == 0 else "agent", "text": t} for i, t in enumerate(textos)]


class DatosTest(unittest.TestCase):
    def test_la_plantilla_no_trae_nada_de_como_atiende_un_negocio(self):
        for p in config.PLANTILLAS_FABRICA.values():
            for privado in (r"\$", r"\bRUT\b", r"banco", r"transferencia", r"abono", r"@", r"https?:", r"horario",
                            r"lunes", r"despach", r"flete", r"pallet", r"pooledge", r"la pintana", r"\d{7,}",
                            r"días hábiles", r"\busted\b"):
                self.assertIsNone(re.search(privado, p["ficha"], re.I), privado)

    def test_la_base_del_agente_no_habla_de_piscinas(self):
        base = (Path(__file__).parent.parent / "prompts/concierge-whatsapp-local.md").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"piscina|perímetro|loseta|pastel[oó]n|7 por 3", base, re.I))

    def test_pooledge_no_usa_plantilla_y_una_desconocida_se_ignora(self):
        memory = SessionMemory()
        with self.assertRaises(ValueError):
            fabrica.asignar(memory, "losetaschile", "losetas")
        with self.assertRaises(ValueError):
            fabrica.asignar(memory, "acme", "otra")
        for dañada in ("vieja", 3, ["losetas"], None):
            memory.clients["acme"] = {"plantilla_fabrica": dañada}
            self.assertEqual(fabrica.plantilla(memory, "acme"), "")
            self.assertIsNone(fabrica.contexto(memory, "acme", "hola", []))


class CalculoTest(unittest.TestCase):
    def lineas(self, mensaje, historia=()):
        return [q for q, _ in fabrica.calcular(mensaje, list(historia)).get("lineas", [])]

    def test_da_lo_mismo_que_la_formula_de_fabrica(self):
        for frase, modelo in (("borde recto", "Borde recto con nariz 50x50"), ("borde ballena", "Borde ballena 50x40"),
                              ("borde ballena con nariz", "Borde ballena nariz 50x50")):
            for forma, dicho in (("rectangular", "rectangular"), ("romana", "romana con escala"),
                                 ("romana simple", "romana sin escala")):
                esperado = calcular_bordes(modelo=modelo, forma=forma, largo_m=8, ancho_m="3.5")
                self.assertEqual(self.lineas(f"{frase} para piscina {dicho} de 8 x 3,5"),
                                 [x["qty"] for x in esperado["lineas"]], (frase, forma))

    def test_junta_los_datos_a_lo_largo_del_chat_y_manda_lo_ultimo(self):
        previo = chat("Bordes para una piscina de 8x4", "¿Su piscina es rectangular?", "sí", "¿Qué modelo?")
        self.assertEqual(self.lineas("el recto", previo), [48, 4])
        self.assertEqual(self.lineas("perdón, mide 6x3", [*previo, *chat("el recto", "Ya")]), [36, 4])

    def test_pide_lo_que_falta_y_no_supone_la_forma(self):
        falta = fabrica.calcular("si", chat("bordes para piscina 8x4", "¿Es rectangular o romana?"))["falta"]
        self.assertTrue(any("rectangular" in f for f in falta))
        self.assertIn("escala", fabrica.calcular("borde ballena, piscina romana 8x4", [])["falta"][0])
        self.assertIn("modelo", fabrica.calcular("piscina rectangular 8x4, ¿recto o ballena? borde recto", [])["falta"][0])

    def test_lo_que_no_tiene_formula_va_a_una_persona(self):
        for m in ("piscina ovalada 6x3 borde recto", "piscina riñon 6x3 borde ballena",
                  "piscina romana con escala 8x4 borde recto con una corrida de extensión"):
            self.assertIn("motivo", fabrica.calcular(m, []), m)

    def test_pastelones_por_superficie(self):
        self.assertEqual(self.lineas("30 m2 de pastelones laja"), [180])
        self.assertEqual(self.lineas("pastelones 40x40 para un patio de 5x6"), [180])
        self.assertEqual(self.lineas("20 m2 de pastelones deck"), [80])
        self.assertEqual(fabrica.calcular("hola, ¿a qué hora abren?", []), {})

    def test_la_medida_de_la_pieza_no_es_la_piscina_ni_la_superficie(self):
        for m in ("quiero laja 40x40 para el patio", "el modelo sol 40x40, para el patio"):
            self.assertEqual(fabrica.calcular(m, []), {"falta": ["cuántos m² quiere cubrir"]}, m)
        previo = chat("piscina rectangular 8x4 borde recto", "Son 48 y 4")
        for m in ("la loseta es de 50x50?", "¿la extensión es de 50x50?"):
            self.assertEqual(self.lineas(m, previo), [48, 4], m)

    def test_lo_que_el_cliente_descarta_no_se_calcula(self):
        self.assertIn("modelo", fabrica.calcular("piscina rectangular 8x4, no quiero ballena", [])["falta"][0])
        previo = chat("piscina rectangular 8x4 borde ballena", "Ya")
        self.assertIn("modelo", fabrica.calcular("ya no quiero ballena", previo)["falta"][0])
        for m in ("no quiero el ballena, prefiero el recto con nariz", "no, ballena no. El recto"):
            self.assertEqual(fabrica.calcular(m, previo)["lineas"][0], (48, "bordes rectos con nariz 50x50"), m)
        self.assertEqual(fabrica.calcular("pastelones, no quiero laja, quiero sol, 10 m2", [])["lineas"],
                         [(60, "pastelones Sol")])
        con_extension = chat("piscina rectangular 8x4 borde recto con 2 corridas de extensión", "Ya")
        self.assertEqual(len(self.lineas("ya", con_extension)), 3)
        self.assertEqual(self.lineas("mejor sin extensión", con_extension), [48, 4])

    def test_obra_parcial_o_varias_piscinas_van_a_una_persona(self):
        for m in ("borde ballena para 3 lados de la piscina rectangular de 8x4",
                  "piscina rectangular 8x4 borde recto, solo por los dos lados largos",
                  "quiero cambiar solo 10 bordes rectos de mi piscina rectangular 8x4",
                  "tengo 2 piscinas rectangulares de 8x4, borde recto"):
            self.assertIn("motivo", fabrica.calcular(m, []), m)

    def test_corrige_un_lado_y_lee_largo_y_ancho(self):
        previo = chat("piscina rectangular 8x4 borde recto", "Son 48")
        self.assertIn("largo", fabrica.calcular("no perdón, el largo es 9", previo)["falta"][0])
        self.assertIn("largo", fabrica.calcular("piscina rectangular 8x4 borde recto, no perdón, el largo es 9", [])["falta"][0])
        self.assertEqual(self.lineas("piscina rectangular borde recto, 8 de largo y 4 de ancho"), [48, 4])
        self.assertEqual(self.lineas("piscina rectangular borde recto, largo 8 m y ancho 4 m"), [48, 4])

    def test_lo_que_ya_tiene_no_se_vuelve_a_pedir(self):
        self.assertEqual(fabrica.calcular("ya tengo borde, solo quiero pastelón laja para 15 m2", []),
                         {"lineas": [(90, "pastelones Laja española")], "nota": ""})

    def test_no_elige_por_el_cliente(self):
        self.assertIn("modelo", fabrica.calcular("no sé si ballena o recto, piscina rectangular 8x4", [])["falta"][0])
        previo = chat("piscina rectangular 8x4 borde ballena", "Ya")
        romana = calcular_bordes(modelo="Borde ballena 50x40", forma="romana", largo_m=8, ancho_m=4)
        self.assertEqual(self.lineas("no es rectangular, es romana con escala", previo),
                         [x["qty"] for x in romana["lineas"]])
        self.assertIn("rectangular", fabrica.calcular("no es rectangular", previo)["falta"][0])

    def test_la_piscina_no_se_cubre_con_pastelones(self):
        previo = chat("quiero borde recto", "¿Medidas de su piscina?", "8x4", "¿Algo más?")
        self.assertEqual(fabrica.calcular("y pastelones laja alrededor", previo)["falta"], ["cuántos m² quiere cubrir"])
        self.assertIn("motivo", fabrica.calcular("y durmientes, 10 m2", chat("20 m2 de pastelones laja", "Ya")))

    def test_dos_medidas_se_confirman(self):
        self.assertIn("motivo", fabrica.calcular("piscina rectangular de 8x4 y otra de 6x3, borde recto", []))
        for m in ("mi terreno mide 20x30, la piscina 8x4 rectangular borde recto",
                  "piscina rectangular 8x4 o 9x4, borde recto"):
            self.assertIn("más de una medida", fabrica.calcular(m, [])["falta"][0], m)
        self.assertEqual(self.lineas("piscina rectangular 8x4x1,5 borde recto"), [48, 4])

    def test_bordes_y_pastelones_juntos_y_respuesta_corta(self):
        self.assertEqual(self.lineas("piscina rectangular 8x4 borde recto y 20 m2 de pastelones laja"), [48, 4, 120])
        self.assertEqual(self.lineas("32", chat("pastelones laja", "¿Cuántos m² quiere cubrir?")), [192])

    def test_la_forma_no_sale_de_una_direccion(self):
        for m in ("despacho en L Florida", "somos de l a serena", "la piscina no es redonda, es rectangular"):
            self.assertEqual(self.lineas(m, chat("piscina rectangular 8x4 borde recto", "Ya")), [48, 4], m)
        self.assertIn("motivo", fabrica.calcular("piscina en L de 8x4 borde recto", []))

    def test_cantidades_de_la_respuesta(self):
        m = "piscina rectangular 8x4 borde recto"
        calculo = fabrica.calcular(m, [])
        for r in ("Necesita cincuenta bordes.", "Necesita bordes: 50.", "Serían 50 de los bordes rectos.",
                  "Son 1.200 pastelones", "Son 60 en total.", "Son 60 baldosas", "Son 60 lozas", "Necesita 8 bordes.",
                  "Necesita 60 de ballena.", "Son unas 60 en total.", "Aproximadamente 60."):
            self.assertTrue(fabrica.cantidades_ajenas(r, calculo, m, []), r)
        for r in ("Son 48 bordes y 4 esquinas.", "Son 52 en total.", "Bordes rectos: 48. Esquinas: 4.",
                  "Para su piscina de 8 x 4 bordes rectos.", "Pesa 15 kg y mide 50 x 50 cm."):
            self.assertEqual(fabrica.cantidades_ajenas(r, calculo, m, []), [], r)
        self.assertEqual(fabrica.cantidades_ajenas("Los colores disponibles son 7.", {"falta": ["x"]}, "hola", []), [])
        for r in ("Sí, una piscina rectangular lleva 4 esquinas.", "Por cada metro lineal son 2 bordes.",
                  "Por metro van 6 pastelones de 40x40.", "Tenemos 3 modelos de bordes."):
            self.assertEqual(fabrica.cantidades_ajenas(r, {}, "hola", []), [], r)


class RespuestaTest(unittest.TestCase):
    def responder(self, mensaje, *respuestas, plantilla="losetas"):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        memory = SessionMemory(path=f"{carpeta.name}/s.json")
        memory.set_client_knowledge("acme", "Vendemos bordes y pastelones. Atendemos en Maipú.")
        if plantilla:
            fabrica.asignar(memory, "acme", plantilla)
        zero = Zero({}, memory=memory)
        self.tareas = []

        def despachar(agente, tarea):
            self.tareas.append(tarea)
            texto = respuestas[min(len(self.tareas), len(respuestas)) - 1]
            return AgentResponse(tarea.task_id, agente, "done", {"reply": texto, "intent": "general"}, "")
        with mock.patch.object(zero, "dispatch", side_effect=despachar):
            return zero.converse_result("acme", mensaje, history=[])

    def test_el_agente_recibe_las_piezas_calculadas_y_nada_de_pooledge(self):
        self.responder("¿cuántos bordes rectos para piscina rectangular de 8x4?", "Serían 48 bordes y 4 esquinas.")
        tarea = self.tareas[0]
        self.assertIn("48 bordes rectos", tarea.instructions)
        self.assertIn("nariz", tarea.data["fabrica"])
        self.assertLessEqual(len(tarea.data["fabrica"]), config.FABRICA_FICHA_MAX_CHARS)
        todo = (tarea.instructions + str(tarea.data)).lower()
        for ajeno in ("pooledge", "la pintana", "falabella", "$"):
            self.assertNotIn(ajeno, todo)
        self.assertNotIn(INSTRUCCIONES[:60], tarea.instructions)

    def test_una_cantidad_inventada_se_corrige_o_va_a_una_persona(self):
        m = "¿cuántos bordes rectos para piscina rectangular de 8x4?"
        self.assertIn("48", self.responder(m, "Necesita 50 bordes.", "Son 48 bordes y 4 esquinas.")["reply"])
        malo = self.responder(m, "Necesita 50 bordes.")
        self.assertEqual((malo["reply"], malo["intent"], len(self.tareas)), ("", "handoff", 2))

    def test_medidas_y_cantidades_del_cliente_no_son_inventos(self):
        for m, r in (("quiero 20 bordes rectos", "Anoto 20 bordes rectos."), ("¿qué miden?", "Los pastelones 40x40 y bordes 50x50."),
                     ("¿cuántos caben?", "En 1 m² caben 6 pastelones de 40x40.")):
            self.assertEqual(self.responder(m, r)["reply"].split()[-1], r.split()[-1])
            self.assertEqual(len(self.tareas), 1, r)

    def test_sin_plantilla_no_cambia_nada(self):
        self.responder("¿cuántos bordes para piscina de 8x4?", "Necesita 50 bordes.", plantilla="")
        self.assertNotIn("fabrica", self.tareas[0].data)
        self.assertEqual(len(self.tareas), 1)


class RutaTest(Base):
    def test_solo_el_administrador_asigna_y_se_puede_quitar(self):
        h = self.cliente()
        ruta = "/api/accesos/plantilla?client=amigo"
        self.assertEqual(self.http.post(ruta, json={"plantilla": "losetas"}, headers=h).status_code, 403)
        r = self.http.post(ruta, json={"plantilla": "losetas"}, headers=self.admin)
        self.assertEqual((r.status_code, r.json()), (200, {"plantilla": "losetas"}))
        vista = self.http.get("/api/accesos?client=amigo", headers=self.admin).json()
        self.assertEqual((vista["plantilla"], vista["plantillas"][0]["id"]), ("losetas", "losetas"))
        self.assertEqual(self.http.post(ruta, json={"plantilla": "x"}, headers=self.admin).status_code, 400)
        self.http.post(ruta, json={"plantilla": ""}, headers=self.admin)
        self.assertEqual(fabrica.plantilla(self.memoria(), "amigo"), "")


if __name__ == "__main__":
    unittest.main()
