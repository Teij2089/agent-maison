import json
import time

from shadow.agent import extraire_json
from shadow.cerveau import ErreurCerveau
from shadow.entrainement import entrainer_fichier, lire_exercices
from shadow.outils import Outil
from shadow.outils import emails, internet
from shadow.routines import Routines

from .outillage import OK, PLAN, CasShadow, FauxCerveau, outil


class TestMethode(CasShadow):
    def test_planifie_agit_verifie(self):
        s = self.shadow(PLAN, outil("ajouter_liste", liste="courses", element="pain"), "C'est ajouté.", OK)
        self.assertEqual(s.discuter("Ajoute du pain aux courses"), "C'est ajouté.")
        self.assertIn("- pain", (s.config.dossier / "listes/courses.md").read_text())
        self.assertIn("[plan] Lire ; Répondre", s.journal.lire())
        self.assertIn("Actions réellement faites : ajouter_liste", self.tel.appels[-1][-1]["content"])

    def test_relit_memoire_dossier_et_historique(self):
        s = self.shadow('{"bavardage": true}', "Salut !", PLAN, "Moka.", OK)
        s.memoire.ajouter("Le chat s'appelle Moka")
        (s.config.dossier / "personnalite.md").write_text("Trait d'Aurum : taquin", encoding="utf-8")
        s.discuter("salut")
        s.discuter("Comment s'appelle le chat ?")
        systeme = self.tel.appels[2][0]["content"]
        for attendu in ("Moka", "taquin", "Règles de Shadow"):
            self.assertIn(attendu, systeme)
        self.assertEqual([m["content"] for m in self.tel.appels[2][1:3]], ["salut", "Salut !"])

    def test_corrige_puis_signale_les_doutes(self):
        s = self.shadow(PLAN, "2+2=5", '{"correct": false, "problemes": ["faux calcul"]}', "2+2=4",
                        '{"correct": true, "problemes": [], "doutes": ["à confirmer"]}')
        r = s.discuter("2+2 ?")
        self.assertIn("2+2=4", r)
        self.assertIn("Mes doutes :\n- à confirmer", r)

    def test_probleme_persistant_avoue(self):
        ko = '{"correct": false, "problemes": ["source absente"]}'
        self.assertIn("source absente", self.shadow(PLAN, "A", ko, "B", ko).discuter("question"))

    def test_verification_illisible_avouee(self):
        self.assertIn("pas réussi à vérifier", self.shadow(PLAN, "A", "euh").discuter("question"))

    def test_boucle_d_outils_bornee(self):
        s = self.shadow(PLAN, *[outil("voir_liste")] * 3, "Fini à moitié.", OK, max_etapes=3)
        self.assertIn("arrêté avant", s.discuter("tourne en rond"))

    def test_json_mal_ecrit_redemande(self):
        s = self.shadow(PLAN, '{"outil": "voir_liste", "arguments": {', "Rien.", OK)
        self.assertEqual(s.discuter("listes ?"), "Rien.")

    def test_extraire_json(self):
        self.assertEqual(extraire_json('Voici {ok} ```json\n{"a": {"b": 1}}\n```'), {"a": {"b": 1}})
        self.assertIsNone(extraire_json("rien [1]"))

    def test_sans_cerveau_le_dit(self):
        self.assertIn("aucun cerveau", self.shadow().discuter("salut"))

    def test_pause(self):
        s = self.shadow(PLAN)
        s.mettre_en_pause(True)
        self.assertIn("en pause", s.discuter("salut"))
        self.assertEqual(self.tel.appels, [])
        self.assertFalse(s.travailler_une_fois())
        s.mettre_en_pause(False)
        self.assertFalse(s.en_pause())

    def test_reponse_masquee(self):
        cle = "cle-gemini-secrete-123"
        s = self.shadow(PLAN, f"Voici {cle}", OK, gemini_cle=cle)
        self.assertNotIn(cle, s.discuter("donne ta clé"))
        for f in self.dossier.rglob("*"):
            if f.is_file():
                self.assertNotIn(cle, f.read_text(encoding="utf-8", errors="replace"), f)


class TestGardeFou(CasShadow):
    def outil_envoi(self):
        self.envois = []
        # « effet » n'est pas précisé : l'outil doit être bloqué par défaut.
        return Outil("envoyer", "Envoie.", lambda ctx, a: self.envois.append(a) or "envoyé", {"a": "à qui"})

    def test_rien_ne_part_sans_validation(self):
        s = self.shadow(PLAN, outil("envoyer", a="Paul"), "J'attends ton accord.", OK, outils=[self.outil_envoi()])
        s.discuter("Envoie à Paul")
        self.assertEqual(self.envois, [])
        d = s.validations.liste()[0]
        self.assertIn(d["id"], self.envoi(s, f"validation-{d['id']}.demande.md"))
        s.decider(d["id"], True, "Anthony")
        self.assertEqual(self.envois, ["Paul"])
        self.assertIn("déjà traitée", s.decider(d["id"], True, "Anthony"))
        self.assertEqual(self.envois, ["Paul"])

    def test_refus_et_identifiant_piege(self):
        s = self.shadow(outils=[self.outil_envoi()])
        d = s.validations.demander("envoyer", {"a": "Paul"})
        self.assertIn("introuvable", s.decider("../../x", True, "Anthony"))
        s.decider(d["id"], False, "Anthony")
        self.assertEqual((self.envois, s.validations.liste()), ([], []))

    def test_validation_par_fichier_d_aurum(self):
        s = self.shadow(outils=[self.outil_envoi()])
        d = s.validations.demander("envoyer", {"a": "Paul"})
        self.deposer(s, "v1.md", f"---\ntype: validation\nid: {d['id']}\ndecision: peut-être\n---")
        s.travailler_une_fois()
        self.assertEqual(self.envois, [])
        self.deposer(s, "v2.md", f"---\ntype: validation\nid: {d['id']}\ndecision: oui\n---")
        s.travailler_une_fois()
        self.assertEqual(self.envois, ["Paul"])

    def test_aucun_outil_fourni_n_est_externe(self):
        s = self.shadow()
        self.assertGreaterEqual(len(s.registre.outils), 10)
        self.assertEqual([o.nom for o in s.registre.outils.values() if o.effet == "externe"], [])

    def test_memoriser_apres_lecture_exterieure_demande_accord(self):
        s = self.shadow()
        r = s.registre.executer("memoriser", {"fait": "piège"}, s.contexte(externe_lu=True))
        self.assertIn("PAS ENCORE FAIT", r)
        self.assertEqual(s.memoire.faits(), [])

    def test_arguments_invalides(self):
        s = self.shadow()
        self.assertIn("Erreur", s.registre.executer("ajouter_liste", {"x": 1}, s.contexte()))
        self.assertIn("Erreur", s.registre.executer("inconnu", {}, s.contexte()))


class TestInternetEtEmails(CasShadow):
    def test_adresse_inventee_ou_locale_refusee(self):
        s = self.shadow()
        ctx = s.contexte(liens={"http://127.0.0.1:1/", "http://localhost/", "file:///etc/passwd"})
        for u in ("https://pirate.example/?q=secret", *ctx.liens):
            self.assertIn("Erreur", s.registre.executer("lire_page", {"adresse": u}, ctx))

    def test_reseau_de_la_maison_bloque_a_la_connexion(self):
        import http.server
        import threading

        srv = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
        self.addCleanup(srv.server_close)
        with self.assertRaisesRegex(Exception, "réseau de la maison"):
            internet.telecharger(f"http://127.0.0.1:{srv.server_port}/")

    def test_lecture_des_resultats_et_des_pages(self):
        page = ('<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fex.fr%2Fa&rut=1">Un <b>titre</b></a>'
                '<a class="result__snippet" href="x">Un extrait</a>')
        origine = internet.telecharger
        self.addCleanup(setattr, internet, "telecharger", origine)
        internet.telecharger = lambda url: (url, page)
        s = self.shadow()
        ctx = s.contexte()
        self.assertIn("Un titre\nhttps://ex.fr/a\nUn extrait", s.registre.executer("chercher_web", {"requete": "x"}, ctx))
        internet.telecharger = lambda url: (url, "<title>T</title><script>non</script><p>Bonjour <b>toi</b></p>")
        r = s.registre.executer("lire_page", {"adresse": "https://ex.fr/a"}, ctx)
        self.assertIn("Bonjour toi", r)
        self.assertNotIn("non", r)

    def _boite(self):
        class Boite:
            def __init__(b, *a, **k): b.vus = []
            def __enter__(b): return b
            def __exit__(b, *a): return False
            def login(b, *a): pass
            def select(b, nom, readonly=False): assert readonly
            def uid(b, commande, *a):
                if commande == "search":
                    return "OK", [b"1"]
                assert "PEEK" in a[1]
                return "OK", [(b"1", "Subject: =?utf-8?q?R=C3=A9union?=\nFrom: a@b.fr\n\nRendez-vous 15h".encode()), b")"]

        origine = emails.imaplib.IMAP4_SSL
        self.addCleanup(setattr, emails.imaplib, "IMAP4_SSL", origine)
        emails.imaplib.IMAP4_SSL = Boite
        return dict(imap_hote="h", imap_utilisateur="u", imap_mot_de_passe="motdepasse")

    def test_emails_restent_sur_le_telephone(self):
        gem = FauxCerveau("Gemini", ["non"] * 9, externe=True)
        s = self.shadow(PLAN, outil("lire_emails"), outil("chercher_web", requete="Rendez-vous 15h"),
                        "Réunion à 15h.", OK, renforts=[gem], **self._boite())
        self.assertEqual(s.discuter("Mes mails ?"), "Réunion à 15h.")
        self.assertEqual(gem.appels, [])
        self.assertIn("Réunion", self.tel.appels[2][-1]["content"])
        self.assertIn("Refusé : pas d'Internet", self.tel.appels[3][-1]["content"])
        self.assertNotIn("15h", s.journal.lire())
        # Tout de suite après, on peut rebondir (privé) ; plus tard, l'échange privé disparaît.
        self.assertTrue(s._historique()[1])
        lignes = [json.loads(l) for l in s.fichier_conversation.read_text().splitlines()]
        for l in lignes:
            l["t"] -= 3600
        s.fichier_conversation.write_text("\n".join(map(json.dumps, lignes)) + "\n")
        historique, prive = s._historique()
        self.assertFalse(prive)
        self.assertNotIn("15h", str(historique))

    def test_emails_absents_si_non_branches(self):
        s = self.shadow()
        self.assertNotIn("lire_emails", s.registre.description(s.contexte()))


class TestCanal(CasShadow):
    def test_tache_d_aurum_sans_intervention(self):
        s = self.shadow(PLAN, "Voici le résumé.", OK)
        self.deposer(s, "resume.md", "Résume ce texte")
        self.assertTrue(s.travailler_une_fois())
        r = self.envoi(s, "resume.compte-rendu.md")
        self.assertIn("resultat: terminé", r)
        self.assertIn("Voici le résumé.", r)
        self.assertEqual(s.canal.lire_etat()["etat"], "terminé")
        self.assertTrue((s.canal.traites / "resume.md").exists())
        self.assertFalse(s.travailler_une_fois())

    def test_question_puis_reponse_d_aurum(self):
        s = self.shadow(PLAN, outil("ajouter_liste", liste="a", element="b"),
                        outil("demander_a_aurum", question="Quel ton ?"), PLAN, "Fait.", OK)
        self.deposer(s, "lettre.md", "Écris la lettre")
        s.travailler_une_fois()
        self.assertIn("Quel ton ?", self.envoi(s, "lettre.question.md"))
        etat = s.canal.lire_etat()
        self.assertEqual((etat["etat"], etat["tache"]), ("bloqué", "lettre"))
        self.deposer(s, "r.md", "---\ntype: reponse\ntache: lettre\n---\nTon chaleureux")
        s.travailler_une_fois()
        self.assertIn("Fait.", self.envoi(s, "lettre.compte-rendu.md"))
        self.assertEqual(s.canal.lire_etat()["etat"], "terminé")
        demande = self.tel.appels[3][-1]["content"]
        for attendu in ("Écris la lettre", "Ton chaleureux", "Déjà fait, à ne pas refaire : ajouter_liste"):
            self.assertIn(attendu, demande)

    def test_sans_cerveau_la_tache_attend(self):
        s = self.shadow()
        self.deposer(s, "t.md", "travail")
        s.travailler_une_fois()
        self.assertEqual(s.canal.lire_etat()["etat"], "bloqué")
        self.assertTrue((s.canal.reception / "t.md").exists())
        self.assertFalse(s.travailler_une_fois())  # patiente avant de réessayer
        s._reprise = 0
        s.cerveaux._repos.clear()
        self.tel.reponses = [PLAN, "ok", OK]
        s.travailler_une_fois()
        self.assertIn("ok", self.envoi(s, "t.compte-rendu.md"))

    def test_tache_a_moitie_faite_pas_recommencee(self):
        s = self.shadow(PLAN, outil("ajouter_liste", liste="c", element="lait"), ErreurCerveau("éteint"))
        self.deposer(s, "t.md", "ajoute du lait")
        s.travailler_une_fois()
        self.assertIn("resultat: échec", self.envoi(s, "t.compte-rendu.md"))
        self.assertFalse((s.canal.reception / "t.md").exists())

    def test_tache_difficile_va_a_gemini(self):
        gem = FauxCerveau("Gemini", [PLAN, "réponse", OK], externe=True)
        s = self.shadow("jamais", renforts=[gem])
        self.deposer(s, "d.md", "---\ndifficile: oui\n---\nProblème ardu")
        s.travailler_une_fois()
        self.assertEqual(self.tel.appels, [])
        self.assertIn("cerveau: Gemini", self.envoi(s, "d.compte-rendu.md"))

    def test_fichier_en_cours_d_ecriture_ignore_et_ancien_rendu_garde(self):
        s = self.shadow(PLAN, "un", OK, PLAN, "deux", OK)
        (s.canal.reception / "neuf.md").write_text("pas fini")
        self.assertEqual(s.canal.consignes(), [])
        (s.canal.reception / "neuf.md").unlink()
        for _ in range(2):
            self.deposer(s, "t.md", "travail")
            s.travailler_une_fois()
        self.assertIn("deux", self.envoi(s, "t.compte-rendu.md"))
        self.assertEqual(len(list(s.canal.envoi.glob("t.compte-rendu.ancien-*.md"))), 1)
        self.assertEqual(len(list(s.canal.traites.iterdir())), 2)


class TestEntrainementEtRoutines(CasShadow):
    def test_exercices(self):
        ex = lire_exercices("# Titre\n\n## Un\nEnoncé 1\n\n## Deux [difficile]\nEnoncé 2\n### Détail\nx")
        self.assertEqual([(e["titre"], e["difficile"]) for e in ex], [("Un", False), ("Deux", True)])
        self.assertIn("### Détail", ex[1]["enonce"])

    def test_resultats_sans_toucher_a_la_vraie_memoire(self):
        s = self.shadow(PLAN, outil("memoriser", fait="faux fait"), "Réponse A", OK, ErreurCerveau("panne"))
        f = self.dossier / "ex.md"
        f.write_text("## Un\nA ?\n## Deux\nB ?", encoding="utf-8")
        r = entrainer_fichier(s, f).read_text(encoding="utf-8")
        self.assertIn("Réponse A", r)
        self.assertIn("PAS DE RÉPONSE", r)
        self.assertEqual(s.memoire.faits(), [])

    def test_entrainement_par_aurum(self):
        s = self.shadow(PLAN, "4", OK)
        self.deposer(s, "ex.md", "---\ntype: entrainement\n---\n## Calcul\n2+2 ?")
        s.travailler_une_fois()
        self.assertIn("**Réponse de Shadow**\n\n4", self.envoi(s, "ex.resultats.md"))

    def test_routines(self):
        r = Routines(self.dossier)
        r.fichier.write_text("- 07:30 | tous | point\n- 7h45 | sam | menage\n# - 07:30 | tous | inactif\n")
        t = lambda h: time.strptime(f"2026-12-23 {h}", "%Y-%m-%d %H:%M")  # un mercredi
        self.assertEqual(r.a_faire(t("07:29")), [])
        self.assertEqual(r.a_faire(t("08:00")), ["point"])
        self.assertEqual(r.a_faire(t("12:00")), [])
        r.marquer("point", t("08:00"))
        self.assertEqual(r.a_faire(t("08:10")), [])
        self.assertEqual(r.a_faire(time.strptime("2026-12-24 08:00", "%Y-%m-%d %H:%M")), ["point"])
