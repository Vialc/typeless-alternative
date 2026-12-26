"""Fala sintética (pulsos com altura e volume controlados): só o trecho que destoa pode ser marcado."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
import numpy as np
import tom

NORMAL, BAIXO, FORTE = (120, .3), (100, .12), (165, .7)


def falar(*trechos, pausa=.3):
    """Cada trecho é (texto, (altura em Hz, volume)); 0,25 s por palavra."""
    som, palavras, t = [], [], 0.0
    ruido = np.random.default_rng(0)
    for texto, (hz, vol) in trechos:
        for p in texto.split():
            n = int(.25 * tom.TAXA); fase = np.arange(n) * hz / tom.TAXA
            som.append(sum(np.sin(2 * np.pi * k * fase) / k for k in range(1, 9)) * vol / 2)
            palavras.append(tom.Palavra(t, t + .25, " " + p)); t += .25
        som.append(np.zeros(int(pausa * tom.TAXA))); t += pausa
    som = np.concatenate(som)
    return (som + ruido.normal(0, .001, len(som))).astype(np.float32), palavras


marcar = lambda *t, **k: tom.marcar(tom.analisar(*falar(*t, **k)))


class Tom(unittest.TestCase):
    def test_fala_uniforme_nao_ganha_marca(self):
        self.assertEqual(marcar(("a reunião mudou para quarta", NORMAL), ("e o cliente vem junto", NORMAL)),
                         "a reunião mudou para quarta e o cliente vem junto")

    def test_aparte_vai_entre_parenteses(self):
        self.assertEqual(marcar(("o valor ficou em dois mil,", NORMAL), ("sem o frete,", BAIXO), ("e vence na sexta feira.", NORMAL)),
                         "o valor ficou em dois mil (sem o frete) e vence na sexta feira.")

    def test_aparte_no_fim_preserva_o_ponto(self):
        self.assertEqual(marcar(("manda a planilha nova para o time,", NORMAL), ("se der tempo.", BAIXO)),
                         "manda a planilha nova para o time (se der tempo).")

    def test_enfase(self):
        self.assertIn("[ênfase] parabéns a todos, [/ênfase]",
                      marcar(("o cliente aprovou o projeto inteiro,", NORMAL), ("parabéns a todos,", FORTE), ("e a entrega ficou para março.", NORMAL)))

    def test_primeira_frase_baixa_nao_e_aparte(self):
        self.assertNotIn("(", marcar(("bom dia", BAIXO), ("a reunião de hoje foi remarcada para quarta", NORMAL)))

    def test_pausa_longa(self):
        self.assertIn("[pausa]", marcar(("o servidor voltou", NORMAL), ("sobre a reunião ela mudou", NORMAL), pausa=.7))

    def test_vazio_e_curto(self):
        self.assertEqual(tom.marcar(tom.analisar(np.zeros(100, np.float32), [])), "")
        self.assertEqual(marcar(("oi", NORMAL)), "oi")


if __name__ == "__main__":
    unittest.main()
