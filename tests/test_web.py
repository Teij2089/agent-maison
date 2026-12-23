import base64
import json
import re
import threading
import time
import urllib.error
import urllib.request

from shadow.web import creer_serveur

from .outillage import OK, PLAN, CasShadow


class TestWeb(CasShadow):
    def lancer(self, *reponses, **reglages):
        self.s = self.shadow(*reponses, web_port=0, **reglages)
        srv = creer_serveur(self.s)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        self.base = f"http://127.0.0.1:{srv.server_port}"

    def appel(self, chemin, corps=None, **entetes):
        donnees = json.dumps(corps).encode() if corps is not None else None
        req = urllib.request.Request(self.base + chemin, donnees, {k.replace("_", "-"): v for k, v in entetes.items()})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=10) as r:
                return r.status, r.read().decode("utf-8", "replace"), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode(), e.headers

    def jeton(self, **entetes):
        return re.search(r'JETON = "([^"]+)"', self.appel("/", **entetes)[1])[1]

    def test_discuter_par_la_page(self):
        self.lancer(PLAN, "Coucou Anthony", OK)
        j = self.jeton()
        self.assertEqual(self.appel("/api/message", {"texte": "salut"}, X_Jeton=j)[0], 202)
        for _ in range(50):
            etat = json.loads(self.appel("/api/etat", X_Jeton=j)[1])
            if len(etat["conversation"]) == 2:
                break
            time.sleep(0.1)
        self.assertEqual(etat["conversation"][1]["texte"], "Coucou Anthony")
        self.assertIn("[Shadow] Coucou Anthony", etat["journal"])

    def test_pause_et_validation(self):
        self.lancer()
        j = self.jeton()
        self.appel("/api/pause", {"pause": True}, X_Jeton=j)
        self.assertTrue(self.s.en_pause())
        self.appel("/api/pause", {"pause": False}, X_Jeton=j)
        d = self.s.validations.demander("memoriser", {"fait": "Il pleut"})
        self.appel("/api/validation", {"id": d["id"], "accord": True}, X_Jeton=j)
        self.assertEqual(len(self.s.memoire.faits()), 1)

    def test_acces_refuses(self):
        self.lancer()
        self.assertEqual(self.appel("/api/etat")[0], 403)
        self.assertEqual(self.appel("/api/pause", {"pause": True})[0], 403)
        self.assertEqual(self.appel("/", Host="pirate.example")[0], 403)
        self.assertEqual(self.appel("/../.env")[0], 404)
        self.assertEqual(self.appel("/api/message", [1], X_Jeton=self.jeton())[0], 400)

    def test_avatar_configurable(self):
        image = self.dossier / "shadow.gif"
        self.lancer(avatar=image)
        self.assertEqual(self.appel("/avatar")[0], 404)
        image.write_bytes(b"GIF89a")
        code, corps, entetes = self.appel("/avatar")
        self.assertEqual((code, corps, entetes["Content-Type"]), (200, "GIF89a", "image/gif"))

    def test_code_obligatoire_sur_le_reseau(self):
        with self.assertRaises(SystemExit):
            creer_serveur(self.shadow(web_hote="0.0.0.0", web_code="court"))
        self.lancer(web_code="un-code-assez-long")
        self.assertEqual(self.appel("/")[0], 401)
        auth = "Basic " + base64.b64encode(b"anthony:un-code-assez-long").decode()
        self.assertEqual(self.appel("/", Authorization=auth)[0], 200)
