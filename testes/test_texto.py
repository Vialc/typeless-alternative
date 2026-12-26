"""Conversa com servidores de mentira, para conferir o que muda entre llama-server, Ollama e LM Studio."""
import json, sys, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parents[1]))
from texto import Editor, ErroLLM

EXTRAS = {"reasoning_effort", "chat_template_kwargs", "top_k", "cache_prompt"}


class Servidor(BaseHTTPRequestHandler):
    modelos, saida, fim, recusa_extras, pedidos = [], "", "stop", False, []

    def log_message(self, *_): pass

    def responder(self, codigo, corpo):
        self.send_response(codigo); self.end_headers(); self.wfile.write(corpo)

    def do_GET(self):
        self.responder(200, json.dumps({"data": self.modelos}).encode())

    def do_POST(self):
        c = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); self.pedidos.append(c)
        if self.recusa_extras and EXTRAS & c.keys():
            return self.responder(400, b'{"error": "unknown field"}')
        if not c["stream"]:
            return self.responder(200, json.dumps({"choices": [{"message": {"content": self.saida}, "finish_reason": self.fim}]}).encode())
        partes = [self.saida[i:i + 3] for i in range(0, len(self.saida), 3)]
        ev = [{"choices": [{"delta": {"content": p}}]} for p in partes] + [{"choices": [{"delta": {}, "finish_reason": self.fim}]}]
        self.responder(200, b"".join(b"data: " + json.dumps(e).encode() + b"\n\n" for e in ev) + b"data: [DONE]\n\n")


class Texto(unittest.TestCase):
    def setUp(self):
        self.s = type("S", (Servidor,), {"modelos": [{"id": "m"}], "pedidos": []})
        self.http = HTTPServer(("127.0.0.1", 0), self.s)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.ed = Editor(f"http://127.0.0.1:{self.http.server_port}/v1/", None)

    def tearDown(self):
        self.http.shutdown(); self.http.server_close()

    def test_escolha_do_modelo(self):
        self.s.modelos = [{"id": "text-embedding-x"}, {"id": "a"}, {"id": "b"}]
        self.assertEqual(self.ed._modelo_em_uso(), "a")          # LM Studio: pula os de embedding
        self.ed.modelo = "b"; self.assertEqual(self.ed._modelo_em_uso(), "b")
        self.s.modelos = [{"id": "b", "status": {"value": "unloaded"}}, {"id": "c", "status": {"value": "loaded"}}]
        self.assertEqual(self.ed._modelo_em_uso(), "c")          # llama-server: o que já está carregado
        self.ed.modelo = None; self.s.modelos = []
        self.assertRaises(ErroLLM, self.ed._modelo_em_uso)

    def test_servidor_que_recusa_campos_extras(self):
        self.s.recusa_extras, self.s.saida = True, "Olá."
        self.assertEqual(self.ed.editar("oi"), "Olá."); self.assertEqual(self.ed.editar("oi"), "Olá.")
        self.assertEqual([bool(EXTRAS & p.keys()) for p in self.s.pedidos], [True, False, False])   # aprende na primeira

    def test_tira_raciocinio_e_marcas(self):
        self.s.saida = "<think>\nhum\n</think>\n\n<transcricao>[pausa] Olá (de novo).</transcricao>"
        self.assertEqual(self.ed.editar("oi"), "Olá (de novo).")

    def test_traducao_lembra_o_idioma_no_fim(self):
        self.assertIn("em inglês", Editor._mensagens("oi", "inglês", ())[-1]["content"])
        self.assertNotIn("Escreva", Editor._mensagens("oi", None, ())[-1]["content"])

    def test_resposta_cortada_ou_vazia_nao_e_colada(self):
        self.s.saida, self.s.fim = "Olá", "length"; self.assertRaises(ErroLLM, self.ed.editar, "oi")
        self.s.saida, self.s.fim = "<think>sem fim", "stop"; self.assertRaises(ErroLLM, self.ed.editar, "oi")

    def test_pergunta_vai_para_a_janela_aos_poucos(self):
        vistos = []; self.s.saida = "<think>x</think>JANELA\nCamberra é a capital."
        self.assertEqual(self.ed.perguntar("?", "", vistos.append), ("JANELA", "Camberra é a capital."))
        self.assertGreater(len(vistos), 3)
        self.assertFalse(any("think" in v or "JANELA" in v for v in vistos))

    def test_pedido_de_texto_nao_passa_pela_janela(self):
        vistos = []; self.s.saida = "COLAR\nPrezado João,\n\nSegue."
        self.assertEqual(self.ed.perguntar("escreve", "sel", vistos.append), ("COLAR", "Prezado João,\n\nSegue."))
        self.assertEqual(vistos, [])

    def test_sem_a_palavra_combinada_nunca_cola(self):
        self.s.saida = "Aqui está o que você pediu: ..."
        self.assertEqual(self.ed.perguntar("?")[0], "JANELA")

    def test_servidor_desligado(self):
        self.assertRaises(ErroLLM, Editor("http://127.0.0.1:9/v1", None).editar, "oi")


if __name__ == "__main__":
    unittest.main()
