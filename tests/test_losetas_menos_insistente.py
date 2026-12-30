"""Dar aire a la conversación (Diego, 2026-12-27). Caso real sin datos del cliente."""
import unittest

from tests.test_losetas_preguntas_de_mas import correr
from zero.losetas_agent import PREGUNTA_DONDE, RECOMIENDA_ROMANA

FOTOS = "En el catálogo salen las fotos de cada borde, se lo dejo de nuevo por aquí."
CAT = {"role": "agent", "text": "Catálogo Bordes de Piscina"}
MODELO = {"role": "agent", "text": "¿Qué modelo de borde le gustó?\n\n• Borde recto con nariz 50x50"}


def h(*turnos):
    return [{"role": "lead", "text": "Hola"}, CAT, *turnos]


class AireTest(unittest.TestCase):
    def test_pide_fotos_recibe_el_catalogo_y_nada_mas(self):
        for acciones in ([], [{"tipo": "catalogo_bordes"}]):
            res, llamadas = correr({"mensaje": FOTOS + "\n\n¿Cuál le gusta más para su piscina?", "acciones": acciones},
                                   mensaje="Puede mandarme fotos de cada borde?", historial=h(MODELO))
            self.assertEqual(res["reply"], FOTOS)
            self.assertEqual(res["catalog_document"]["category"], "bordes")
            self.assertEqual(len(llamadas), 1)

    def test_no_repite_la_pregunta_ni_la_lista_si_consulta_otra_cosa(self):
        res, llamadas = correr({"mensaje": "Sí, llegamos a Curicó.\n\n¿Qué modelo le interesó?\n\n• Borde ballena 50x40"},
                               mensaje="Cuánto sale el despacho a Curicó", historial=h(MODELO))
        self.assertEqual(res["reply"], "Sí, llegamos a Curicó.")
        self.assertNotIn("catalog_document", res)
        self.assertEqual(len(llamadas), 1)

    def test_si_contesta_sigue_con_el_dato_que_falta(self):
        res, _ = correr({"mensaje": "¿Es rectangular o romana?"}, mensaje="7 x 3,5",
                        historial=h({"role": "agent", "text": "¿Cuáles son las medidas de su piscina?"}))
        self.assertEqual(res["reply"], "¿Es rectangular o romana?")

    def test_aclarar_la_forma_conserva_su_pregunta(self):
        texto = "La romana tiene una escalera curva.\n\n¿Cuál se parece a la suya?"
        res, _ = correr({"mensaje": texto}, mensaje="Cuál es cuál",
                        historial=h({"role": "agent", "text": "¿Es rectangular o romana?"}))
        self.assertEqual(res["reply"], texto)

    def test_la_ubicacion_se_pregunta_despues_de_elegir_despacho(self):
        texto = "Se cobra según la ubicación.\n\n¿Cuál sería su ubicación?"
        pedido = {"modelo": "Borde recto con nariz 50x50", "forma": "rectangular", "largo_m": 6, "ancho_m": 3}
        res, _ = correr({"mensaje": texto, "pedido": pedido}, mensaje="Despacho, cuánto sale?",
                        historial=h({"role": "agent", "text": "¿Necesita despacho o retira usted?"}))
        self.assertEqual(res["reply"], texto)

    def test_primera_respuesta_mantiene_catalogo_y_medidas(self):
        texto = "Hola, buenas tardes\n\n¿Cuáles son las medidas de su piscina?"
        res, _ = correr({"mensaje": texto}, mensaje="Hola, me manda el catálogo?",
                        historial=[{"role": "lead", "text": "Hola"}])
        self.assertIn("¿Cuáles son las medidas de su piscina?", res["reply"])
        self.assertEqual(res["catalog_document"]["category"], "bordes")

    def test_hablar_del_catalogo_ya_enviado_no_lo_repite(self):
        res, _ = correr({"mensaje": "Los valores están en el catálogo que le envié."}, mensaje="¿Y el valor?",
                        historial=h())
        self.assertNotIn("catalog_document", res)


class RomanaTest(unittest.TestCase):
    FORMA = {"role": "agent", "text": "¿Cuál se parece a la suya?"}
    ROMANA = {"forma": "romana", "largo_m": 7, "ancho_m": 3.5}
    LISTA = "¿Qué modelo de borde le gustó?\n\n• Borde recto con nariz 50x50\n• Borde ballena 50x40"

    def test_ofrece_ballena_en_vez_de_la_lista(self):
        res, llamadas = correr({"mensaje": self.LISTA, "pedido": self.ROMANA}, mensaje="La romana",
                               historial=h(self.FORMA))
        self.assertEqual(res["reply"], RECOMIENDA_ROMANA)
        self.assertEqual(len(llamadas), 1)

    def test_respeta_el_modelo_que_eligio_el_cliente(self):
        pedido = {**self.ROMANA, "modelo": "Borde recto con nariz 50x50"}
        res, _ = correr({"mensaje": "¿Necesita despacho o retira usted?", "pedido": pedido},
                        mensaje="Borde nariz recto", historial=h(self.FORMA))
        self.assertEqual(res["reply"], "¿Necesita despacho o retira usted?")

    def test_rectangular_sigue_preguntando_el_modelo(self):
        res, _ = correr({"mensaje": self.LISTA, "pedido": {**self.ROMANA, "forma": "rectangular"}},
                        mensaje="Rectangular", historial=h(self.FORMA))
        self.assertEqual(res["reply"], self.LISTA)

    def test_no_recomienda_dos_veces(self):
        res, _ = correr({"mensaje": self.LISTA, "pedido": self.ROMANA}, mensaje="No, otro",
                        historial=h({"role": "agent", "text": RECOMIENDA_ROMANA}))
        self.assertEqual(res["reply"], self.LISTA)


class MedidasPrimeroTest(unittest.TestCase):
    MEDIDAS = "¿Cuáles son las medidas de su piscina?"
    MODELO = "¿Qué modelo de borde le interesó?\n\n• Borde ballena 50x40"

    def test_cambia_cualquier_otra_pregunta_sin_segunda_llamada(self):
        for otra in (self.MODELO, "¿Es rectangular o romana?", "¿De qué comuna es usted?"):
            res, llamadas = correr({"mensaje": "Sí, despachamos.\n\n" + otra, "pedido": {}},
                                   mensaje="Quiero bordes, despachan?", historial=[{"role": "lead", "text": "Hola"}])
            self.assertEqual(res["reply"], "Sí, despachamos.\n\n" + self.MEDIDAS)
            self.assertEqual(len(llamadas), 1)

    def test_no_toca_pastelones_ni_piezas_sueltas_ni_medidas_ya_dadas(self):
        for texto in ("Quiero pastelones", "Necesito 4 esquinas", "Es de 7 x 3,5"):
            res, _ = correr({"mensaje": self.MODELO, "pedido": {}}, mensaje=texto)
            self.assertEqual(res["reply"], self.MODELO, texto)

    def test_si_no_tiene_las_medidas_no_insiste(self):
        res, _ = correr({"mensaje": "¿Es rectangular o romana?", "pedido": {}}, mensaje="No las tengo",
                        historial=h({"role": "agent", "text": self.MEDIDAS}))
        self.assertEqual(res["reply"], "¿Es rectangular o romana?")


class SinComunaTest(unittest.TestCase):
    GRANDE = {"modelo": "Borde recto con nariz 50x50", "forma": "rectangular", "largo_m": 6, "ancho_m": 3}

    def test_una_sola_pregunta_y_sin_comuna_despues_de_la_ubicacion_de_la_fabrica(self):
        salida = {"mensaje": "Somos de Santiago.\n\n¿De qué comuna es usted, para ver si llegamos con nuestros despachos?",
                  "pedido": self.GRANDE, "acciones": [{"tipo": "ubicacion"}]}
        res, llamadas = correr(salida, mensaje="De donde son ustedes?",
                               historial=h({"role": "agent", "text": "¿Necesita despacho o retira usted?"}))
        self.assertTrue(res["reply"].startswith("Somos de Santiago."))
        self.assertTrue(res["reply"].endswith(PREGUNTA_DONDE))
        self.assertNotIn("comuna", res["reply"])
        self.assertEqual(len(llamadas), 1)

    def test_pregunta_donde_seria_el_despacho_y_no_de_donde_es(self):
        for dicha in ("¿De dónde es usted?", "¿De dónde nos escribe?",
                      "¿De dónde es usted y cuál sería su dirección o ubicación?"):
            res, llamadas = correr({"mensaje": dicha, "pedido": self.GRANDE}, mensaje="Con despacho",
                                   historial=h({"role": "agent", "text": "¿Necesita despacho o retira usted?"}))
            self.assertEqual(res["reply"], "¿Dónde sería el despacho?")
            self.assertEqual(len(llamadas), 1)

    def test_la_pregunta_nueva_tampoco_va_antes_que_las_medidas(self):
        res, _ = correr({"mensaje": "Sí, despachamos.\n\n¿Dónde sería el despacho?", "pedido": {}},
                        mensaje="¿Hacen despachos?", historial=[])
        self.assertNotIn("Dónde sería", res["reply"])
        self.assertIn("medidas", res["reply"])

    def test_nombrar_la_comuna_sin_preguntar_no_se_toca(self):
        res, _ = correr({"mensaje": "Sí, llegamos a esa comuna."}, mensaje="¿Llegan a Paine?")
        self.assertEqual(res["reply"], "Sí, llegamos a esa comuna.")

    def test_si_consulta_otra_cosa_no_la_repite(self):
        res, _ = correr({"mensaje": "Sí, son antideslizantes.\n\n¿De dónde es usted?", "pedido": self.GRANDE},
                        mensaje="¿Son antideslizantes?", historial=h({"role": "agent", "text": PREGUNTA_DONDE}))
        self.assertEqual(res["reply"], "Sí, son antideslizantes.")

    def test_confirma_que_llegamos_sin_nombrar_camiones(self):
        for dicho, queda in (
                ("Sí, llegamos a Isla de Maipo con nuestros camiones.", "Sí, llegamos a Isla de Maipo."),
                ("Sí, con nuestros camiones llegamos a Paine.", "Sí, llegamos a Paine."),
                ("Con nuestros camiones llegamos a Paine.", "Llegamos a Paine.")):
            res, llamadas = correr({"mensaje": dicho}, mensaje="De Isla de Maipo")
            self.assertEqual(res["reply"], queda)
            self.assertEqual(len(llamadas), 1)
