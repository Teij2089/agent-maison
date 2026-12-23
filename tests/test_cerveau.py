import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from shadow.cerveau import AucunCerveau, CerveauHTTP, ErreurCerveau, Selecteur, creer_selecteur, nettoyer
from shadow.config import Config

from .outillage import FauxCerveau

M = [{"role": "user", "content": "salut"}]


class TestChoix(unittest.TestCase):
    def setUp(self):
        self.tel = FauxCerveau("téléphone", ["tel"] * 5)
        self.gem = FauxCerveau("Gemini", ["gem"] * 5, externe=True)
        self.s = Selecteur(self.tel, [self.gem])

    def test_telephone_d_abord(self):
        self.assertEqual(self.s.demander(M), "tel")
        self.assertEqual(self.gem.appels, [])

    def test_gemini_si_difficile(self):
        self.assertEqual(self.s.demander(M, difficile=True), "gem")
        self.assertEqual(self.tel.appels, [])

    def test_gemini_si_le_telephone_echoue_puis_repos(self):
        self.tel.reponses = [ErreurCerveau("injoignable"), "tel"]
        self.assertEqual(self.s.demander(M), "gem")
        self.assertEqual(self.s.demander(M), "gem")
        self.assertEqual(len(self.tel.appels), 1)  # pas harcelé pendant la minute de repos
        self.s._repos.clear()
        self.assertEqual(self.s.demander(M), "tel")

    def test_telephone_si_difficile_et_gemini_en_panne(self):
        self.gem.reponses = [ErreurCerveau("erreur HTTP 429")]
        self.assertEqual(self.s.demander(M, difficile=True), "tel")

    def test_second_modele_gemini_si_quota(self):
        s = Selecteur(None, [FauxCerveau("g1", [ErreurCerveau("429")]), self.gem])
        self.assertEqual(s.demander(M), "gem")

    def test_prive_ne_va_jamais_a_gemini(self):
        self.tel.reponses = [ErreurCerveau("injoignable")]
        for difficile in (True, False):
            with self.assertRaises(AucunCerveau):
                self.s.demander(M, difficile=difficile, prive=True)
        self.assertEqual(self.gem.appels, [])

    def test_aucun_cerveau(self):
        with self.assertRaises(AucunCerveau):
            Selecteur().demander(M)

    def test_secret_masque_avant_envoi(self):
        self.s.masquer = lambda t: t.replace("salut", "***")
        self.s.demander(M)
        self.assertEqual(self.tel.appels[0][0]["content"], "***")

    def test_creation_selon_reglages(self):
        s = creer_selecteur(Config(dossier=Path("x"), phone_url="http://tel:8000", gemini_cle="k" * 20))
        self.assertEqual(s.telephone.url, "http://tel:8000/v1")
        self.assertEqual(len(s.renforts), 2)
        self.assertTrue(all(r.externe for r in s.renforts))
        self.assertNotIn("k" * 20, repr(Config(dossier=Path("x"), gemini_cle="k" * 20)))


class FauxServeur(BaseHTTPRequestHandler):
    recu = []
    reponse = (200, {"choices": [{"message": {"content": "<think>hum</think>Bonjour"}}]})

    def log_message(self, *a):
        pass

    def _envoyer(self, code, corps):
        d = json.dumps(corps).encode()
        self.send_response(code)
        if code == 302:
            self.send_header("Location", "/vole")
        self.send_header("Content-Length", str(len(d)))
        self.end_headers()
        self.wfile.write(d)

    def do_GET(self):
        self.recu.append(("GET", self.path, None, self.headers.get("Authorization")))
        self._envoyer(200, {"data": [{"id": "gemma-4-e4b"}]})

    def do_POST(self):
        corps = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.recu.append(("POST", self.path, corps, self.headers.get("Authorization")))
        self._envoyer(*self.reponse)


class TestHTTP(unittest.TestCase):
    def setUp(self):
        FauxServeur.recu = []
        FauxServeur.reponse = (200, {"choices": [{"message": {"content": "<think>hum</think>Bonjour"}}]})
        self.srv = HTTPServer(("127.0.0.1", 0), FauxServeur)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.url = f"http://127.0.0.1:{self.srv.server_port}"

    def test_format_openai_et_modele_decouvert(self):
        c = CerveauHTTP("téléphone", self.url, cle="jeton", direct=True)
        self.assertEqual(c.demander(M), "Bonjour")
        _, chemin, corps, auth = FauxServeur.recu[1]
        self.assertEqual((chemin, corps["model"], corps["messages"], auth),
                         ("/v1/chat/completions", "gemma-4-e4b", M, "Bearer jeton"))

    def test_erreurs(self):
        for reponse in ((500, {}), (200, {}), (200, []), (200, {"choices": [{"message": {"content": ""}}]})):
            FauxServeur.reponse = reponse
            with self.assertRaises(ErreurCerveau):
                CerveauHTTP("t", self.url, "m", direct=True).demander(M)

    def test_redirection_refusee(self):
        FauxServeur.reponse = (302, {})
        with self.assertRaises(ErreurCerveau):
            CerveauHTTP("t", self.url, "m", cle="secret", direct=True).demander(M)
        self.assertEqual(len(FauxServeur.recu), 1)

    def test_injoignable_ou_adresse_invalide(self):
        for url in ("http://127.0.0.1:1", "192.168.1.2:8000", "http://x:port", "n'importe quoi"):
            with self.assertRaises(ErreurCerveau):
                CerveauHTTP("t", url, "m", direct=True).demander(M)

    def test_nettoyer(self):
        self.assertEqual(nettoyer("<|channel>thought\nabc<channel|>Salut"), "Salut")
