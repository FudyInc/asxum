"""Dar aire a la conversación (Diego, 2026-12-27). Caso real sin datos del cliente."""
import unittest

from tests.test_losetas_preguntas_de_mas import correr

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
