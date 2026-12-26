import sys, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from atalho import GestoTecla, SEGURAR_S

ALT, CTRL, SHIFT, Q, ESC, ESPACO = 0xA5, 0xA2, 0xA0, 0x51, 0x1B, 0x20


class Gestos(unittest.TestCase):
    def setUp(self):
        self.r = []
        self.painel = False
        self.g = GestoTecla(ALT, lambda m: self.r.append({"traducao": "trad", "fala": "dita"}.get(m, m)),
                            lambda: self.r.append("fim"), lambda: self.r.append("cancela"),
                            lambda m: self.r.append("->" + m), lambda: self.painel)

    def toque(self, vk=ALT):
        self.g.evento(CTRL, True); self.g.evento(vk, True)   # AltGr no ABNT2 manda Ctrl junto
        self.g.evento(CTRL, False); self.g.evento(vk, False)

    def test_toque_liga_e_desliga(self):
        self.toque(); self.assertEqual(self.r, ["dita"])
        self.toque(); self.assertEqual(self.r, ["dita", "fim"])

    def test_segurar_grava_ate_soltar(self):
        self.g.evento(ALT, True)
        for _ in range(5): self.g.evento(ALT, True)          # repetição do teclado
        time.sleep(SEGURAR_S + .1); self.assertEqual(self.r, ["dita"])
        self.g.evento(ALT, False); self.assertEqual(self.r, ["dita", "fim"])

    def test_shift_antes_ou_depois_traduz(self):
        self.g.evento(SHIFT, True); self.toque(); self.g.evento(SHIFT, False); self.toque()
        self.g.evento(ALT, True); self.g.evento(SHIFT, True); self.g.evento(ALT, False); self.g.evento(SHIFT, False)
        self.assertEqual(self.r, ["trad", "fim", "trad"])

    def test_altgr_com_letra_nao_dispara(self):
        self.g.evento(ALT, True)
        self.assertFalse(self.g.evento(Q, True)); self.g.evento(Q, False); self.g.evento(ALT, False)
        time.sleep(SEGURAR_S + .1); self.assertEqual(self.r, [])

    def test_altgr_com_letra_durante_gravacao_nao_encerra(self):
        self.toque(); self.g.evento(ALT, True); self.g.evento(Q, True); self.g.evento(ALT, False)
        self.assertEqual(self.r, ["dita"])

    def test_esc_cancela_e_e_engolido_so_gravando(self):
        self.assertFalse(self.g.evento(ESC, True))
        self.toque(); self.assertTrue(self.g.evento(ESC, True)); self.assertFalse(self.g.evento(ESC, True))
        self.assertEqual(self.r, ["dita", "cancela"])

    def test_espaco_pergunta_e_nunca_chega_ao_programa(self):
        for _ in range(2):      # abrir e encerrar com a mesma combinação
            self.g.evento(CTRL, True); self.g.evento(ALT, True)
            self.assertTrue(self.g.evento(ESPACO, True)); self.assertTrue(self.g.evento(ESPACO, True))
            self.g.evento(CTRL, False); self.g.evento(ALT, False)
            self.assertTrue(self.g.evento(ESPACO, True)); self.assertTrue(self.g.evento(ESPACO, False))
        self.assertFalse(self.g.evento(ESPACO, True)); self.assertFalse(self.g.evento(ESPACO, False))
        self.assertEqual(self.r, ["pergunta", "fim"])

    def test_espaco_ou_shift_atrasados_mudam_o_modo_ao_segurar(self):
        for tecla, modo in ((ESPACO, "->pergunta"), (SHIFT, "->traducao")):
            self.r.clear(); self.g.evento(ALT, True); time.sleep(SEGURAR_S + .1)
            self.g.evento(tecla, True); self.g.evento(tecla, False); self.g.evento(ALT, False)
            self.assertEqual(self.r, ["dita", modo, "fim"])

    def test_shift_ou_espaco_ao_encerrar_nao_mudam_o_modo(self):
        self.toque(); self.g.evento(ALT, True); self.g.evento(ESPACO, True); self.g.evento(ESPACO, False); self.g.evento(ALT, False)
        self.assertEqual(self.r, ["dita", "fim"])

    def test_esc_fecha_o_painel_so_quando_aberto(self):
        self.painel = True; self.assertTrue(self.g.evento(ESC, True))
        self.painel = False; self.assertFalse(self.g.evento(ESC, True)); self.assertEqual(self.r, [])


if __name__ == "__main__":
    unittest.main()
