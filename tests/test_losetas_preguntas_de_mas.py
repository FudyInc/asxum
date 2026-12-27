"""El agente calcula primero y pregunta la entrega solo si el pedido alcanza (Diego, 2026-12-27).

Casos reales de la semana del 19 al 27 de diciembre, sin datos de clientes. Ninguna prueba
llama a Claude."""
import unittest
from unittest import mock

from tests.test_losetas_agent import FICHA, modelo
from zero import losetas_review
from zero.losetas_agent import SIN_DESPACHO, preguntas_de_mas, responder, total_pedido
from zero.memory import SessionMemory

PRICING = {"currency": "CLP", "iva_rate": 0, "items": [
    {"id": "borde-recto-nariz-50x50", "name": "Borde recto con nariz 50x50", "unit_price": 6000, "unit": "unidad"},
    {"id": "esquina-piscina-50x50", "name": "Esquina piscina 50x50", "unit_price": 3800, "unit": "unidad"},
    {"id": "extension-borde-piscina", "name": "Extensión 50x50", "unit_price": 3800, "unit": "unidad"},
    {"id": "pastelones-40x40", "name": "Pastelones 40x40", "unit_price": 1600, "unit": "unidad"}]}
RECTO = "Borde recto con nariz 50x50"
CHICA = {"modelo": RECTO, "forma": "rectangular", "largo_m": 5, "ancho_m": 2}
GRANDE = {"modelo": RECTO, "forma": "rectangular", "largo_m": 6, "ancho_m": 3}
SUELTAS = {"piezas": [{"id": "extension-borde-piscina", "cantidad": 25},
                      {"id": "esquina-piscina-50x50", "cantidad": 1}]}
ENTREGA = "¿Necesita despacho o retira usted?"


def correr(*salidas, mensaje="Rectangular", historial=None):
    llamar = modelo(*salidas)
    res = responder(mensaje, historial or [{"role": "lead", "text": "Hola"},
                                           {"role": "agent", "text": "Catálogo Bordes de Piscina"}],
                    knowledge=FICHA, pricing_raw=PRICING, nombres=[], llamar=llamar)
    return res, llamar.llamadas


class TotalTest(unittest.TestCase):
    def test_una_piscina_chica_no_llega_al_minimo(self):
        self.assertEqual(total_pedido(CHICA, PRICING), 183200)
        self.assertGreater(total_pedido(GRANDE, PRICING), 200000)

    def test_piezas_sueltas_y_pastelones(self):
        self.assertEqual(total_pedido(SUELTAS, PRICING), 98800)
        self.assertEqual(total_pedido({"modelo": "Sol", "m2": 10}, PRICING) % 1600, 0)

    def test_sin_datos_o_pieza_desconocida_no_hay_total(self):
        for pedido in ({}, {"modelo": RECTO}, {"piezas": [{"id": "otra", "cantidad": 3}]},
                       {"piezas": [{"id": "esquina-piscina-50x50", "cantidad": 0}]}):
            self.assertIsNone(total_pedido(pedido, PRICING))


class PreguntaEntregaTest(unittest.TestCase):
    def test_bajo_el_minimo_se_corrige_y_no_pregunta_ubicacion(self):
        res, llamadas = correr(
            {"mensaje": "¿Cuál sería su ubicación, para ver el despacho?", "acciones": [], "pedido": SUELTAS},
            {"mensaje": SIN_DESPACHO, "acciones": [{"tipo": "derivar", "motivo": "Piezas sueltas"}],
             "pedido": SUELTAS}, mensaje="Necesito 25 extensiones y un esquinero")
        self.assertEqual(len(llamadas), 2)
        self.assertIn("no llega a $200.000", llamadas[1][1])
        self.assertEqual(res["reply"], SIN_DESPACHO)
        self.assertEqual(res["attention"], "Piezas sueltas")

    def test_si_insiste_la_pregunta_no_sale(self):
        mala = {"mensaje": f"Sí, lo tenemos.\n\n{ENTREGA}", "acciones": [], "pedido": CHICA}
        res, llamadas = correr(mala, mala)
        self.assertEqual(len(llamadas), 2)
        self.assertEqual(res["reply"], "Sí, lo tenemos.")

    def test_sobre_el_minimo_la_pregunta_es_correcta(self):
        res, llamadas = correr({"mensaje": ENTREGA, "acciones": [], "pedido": GRANDE})
        self.assertEqual((len(llamadas), res["reply"]), (1, ENTREGA))

    def test_sin_pedido_completo_primero_va_el_producto(self):
        res, llamadas = correr(
            {"mensaje": "Sí, despachamos.\n\n¿De qué comuna es usted?", "acciones": [], "pedido": {}},
            {"mensaje": "Sí, despachamos.\n\n¿Cuáles son las medidas de su piscina?", "acciones": [],
             "pedido": {}}, mensaje="¿Envían a regiones?")
        self.assertEqual(len(llamadas), 1)  # el código la cambia por las medidas, sin segundo intento
        self.assertIn("medidas", res["reply"])

    def test_forma_que_no_se_calcula_sola_puede_preguntar(self):
        pedido = {**GRANDE, "forma": "romana", "corridas_extension": 1}
        self.assertEqual(preguntas_de_mas({"mensaje": ENTREGA, "pedido": pedido}, PRICING, [], ""), [])

    def test_no_pregunta_la_transportista_salvo_que_el_cliente_la_nombre(self):
        salida = {"mensaje": "¿Qué empresa de transporte prefiere?", "pedido": GRANDE}
        self.assertTrue(preguntas_de_mas(salida, PRICING, [], "Soy de Tocopilla"))
        self.assertEqual(preguntas_de_mas(salida, PRICING, [], "¿Lo llevan a la agencia?"), [])

    def test_otras_formas_de_preguntar_la_transportista(self):
        for texto in ("¿Con qué empresa le gustaría enviarlo?", "¿Tiene alguna empresa de preferencia?"):
            self.assertTrue(preguntas_de_mas({"mensaje": texto, "pedido": GRANDE}, PRICING, [], "A Tocopilla"), texto)
        self.assertEqual(preguntas_de_mas({"mensaje": "¿Qué modelo le interesó?", "pedido": {}}, PRICING, [], ""), [])

    def test_si_insiste_con_la_transportista_no_sale_y_lo_ve_el_equipo(self):
        insiste = {"mensaje": "Va por transporte externo.\n\n¿Con qué empresa le gustaría enviarlo?",
                   "pedido": GRANDE, "acciones": []}
        res, llamadas = correr(insiste, insiste, mensaje="Despacho a Tocopilla")
        self.assertEqual(len(llamadas), 2)
        self.assertEqual(res["reply"], "Va por transporte externo.")
        self.assertIn("transporte", res["attention"])

    def test_presupuesto_en_el_primer_mensaje_lleva_catalogo(self):
        accion = {"tipo": "presupuesto_bordes", **CHICA, "entrega": "retiro"}
        salida = {"mensaje": "Le preparo el presupuesto.", "pedido": CHICA, "acciones": [accion]}
        res, _ = correr(salida, mensaje="Borde para piscina 5x2", historial=[{"role": "lead", "text": "Hola"}])
        self.assertTrue(res.get("quote"))
        self.assertEqual(res["catalog_document"]["category"], "bordes")
        res, _ = correr(salida, mensaje="Solo el borde")  # ya lo tenía
        self.assertNotIn("catalog_document", res)

    def test_hablar_de_despacho_sin_preguntar_no_se_corrige(self):
        salida = {"mensaje": "Sí, despachamos a toda la Región Metropolitana.", "pedido": {}}
        self.assertEqual(preguntas_de_mas(salida, PRICING, [], "¿Despachan?"), [])


class PresupuestoTest(unittest.TestCase):
    def test_bajo_el_minimo_va_con_retiro_sin_preguntar_y_sin_color(self):
        res, llamadas = correr({"mensaje": "Le preparo el presupuesto.", "pedido": CHICA,
                                "acciones": [{"tipo": "presupuesto_bordes", **CHICA}]})
        self.assertEqual(len(llamadas), 1)
        self.assertTrue(res["quote"]["delivery_detail"].startswith("Retiro en fábrica"))
        self.assertEqual(res["reply"], "Le preparo el presupuesto.")
        self.assertIsNone(res["selected_tone"])

    def test_si_pidio_despacho_se_le_dice_y_el_equipo_lo_ve(self):
        res, _ = correr({"mensaje": "Le preparo el presupuesto.", "pedido": CHICA,
                         "acciones": [{"tipo": "presupuesto_bordes", **CHICA, "entrega": "Quilicura"}]})
        self.assertEqual(res["reply"], f"{SIN_DESPACHO}\n\nLe preparo el presupuesto.")
        self.assertIn("Quilicura", " ".join(res["quote"]["review_notes"]))

    def test_sobre_el_minimo_conserva_el_despacho(self):
        res, _ = correr({"mensaje": "Le preparo el presupuesto.", "pedido": GRANDE,
                         "acciones": [{"tipo": "presupuesto_bordes", **GRANDE, "entrega": "Quilicura"}]})
        self.assertEqual(res["quote"]["delivery_detail"], "Despacho: Quilicura")


class ColorDespuesTest(unittest.TestCase):
    def test_gama_se_envia_despues_y_queda_en_el_historial(self):
        memoria = SessionMemory(None)
        memoria.register_client("losetaschile", "STARTER")
        draft = {"lead": "56900000002", "phone": "56900000002", "chat_id": "56900000002@c.us"}
        with mock.patch("zero.whatsapp_web.send_catalog_image", return_value={"id": "x"}) as enviar:
            losetas_review._send_color_range(memoria, "losetaschile", "56911111111", draft)
        self.assertEqual(enviar.call_args.args[3], "gama-bordes-piscina.jpeg")
        self.assertEqual(len(memoria.get_conversation("losetaschile", "56900000002")), 1)
        with mock.patch("zero.whatsapp_web.send_catalog_image", side_effect=RuntimeError("caído")):
            losetas_review._send_color_range(memoria, "losetaschile", "56911111111", draft)
        self.assertEqual(len(memoria.get_conversation("losetaschile", "56900000002")), 1)

    def test_el_color_elegido_despues_no_emite_otro_borrador(self):
        memoria = SessionMemory(None)
        memoria.register_client("losetaschile", "STARTER")
        borrador = {"lead": "L", "status": "final_published", "color": None, "quote": {"lines": []}}
        memoria.clients["losetaschile"]["review_drafts"] = {"d1": borrador}
        res = losetas_review.customer_review_change(memoria, "losetaschile", "L", "Gris", [], "en revisión")
        self.assertTrue(res["wait"])
        self.assertNotIn("quote", res)
        losetas_review.record_review_change(memoria, "losetaschile", res)
        self.assertEqual((borrador["color"], borrador["status"]), ("gris", "final_published"))


if __name__ == "__main__":
    unittest.main()
