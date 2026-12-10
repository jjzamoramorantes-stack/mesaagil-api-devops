import unittest

from dominio import Estado, MotivoRequerido, TransicionInvalida, validar_cambio_estado


class DominioTest(unittest.TestCase):
    def test_rechaza_reapertura_sin_motivo(self):
        for motivo in (None, "", " \t "):
            with self.subTest(motivo=motivo), self.assertRaises(MotivoRequerido):
                validar_cambio_estado(Estado.CERRADA, Estado.ABIERTA, motivo)

    def test_normaliza_motivo_en_reapertura(self):
        motivo = validar_cambio_estado(
            Estado.CERRADA, Estado.ABIERTA, "  Se repite el error al guardar.  "
        )
        self.assertEqual(motivo, "Se repite el error al guardar.")

    def test_rechaza_transicion_prohibida(self):
        with self.assertRaises(TransicionInvalida):
            validar_cambio_estado(Estado.ABIERTA, Estado.ABIERTA)
            validar_cambio_estado(Estado.EN_PROGRESO, Estado.ABIERTA)

    def test_mismo_estado_no_hace_nada(self):
        self.assertIsNone(validar_cambio_estado(Estado.ABIERTA, Estado.ABIERTA))
