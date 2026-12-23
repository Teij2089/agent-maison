import os
import time
from pathlib import Path

from shadow.cerveau import ErreurCerveau

from .outillage import OK, PLAN, CasShadow, FauxCerveau, outil


class TestDiscussion(CasShadow):
    def message(self, s, texte, nom="app-m1", **champs):
        entete = "\n".join(f"{k}: {v}" for k, v in {"type": "discussion", **champs}.items())
        self.deposer(s, f"{nom}.md", f"---\n{entete}\n---\n{texte}")

    def vieillir(self, s, nom="app-m1"):
        os.utime(s.canal.reception / f"{nom}.md", (time.time() - 10,) * 2)

    def test_un_seul_passage(self):
        s = self.shadow("Tranquille, et toi ?")
        s.memoire.ajouter("Le chat s'appelle Moka")
        (s.config.dossier / "personnalite.md").write_text("Trait d'Aurum : taquin", encoding="utf-8")
        self.assertEqual(s.converser("Ça va ?"), ("Tranquille, et toi ?", True, False))
        self.assertEqual(len(self.tel.appels), 1)
        systeme = self.tel.appels[0][0]["content"]
        for attendu in ("Moka", "taquin", "Règles de Shadow", "simple discussion"):
            self.assertIn(attendu, systeme)
        self.assertNotIn("voix haute", systeme)

    def test_suit_le_fil(self):
        s = self.shadow("Moka.", "Trois ans.")
        s.converser("Comment s'appelle le chat ?")
        s.converser("Et quel âge a-t-il ?")
        self.assertEqual([m["content"] for m in self.tel.appels[1][1:]],
                         ["Comment s'appelle le chat ?", "Moka.", "Et quel âge a-t-il ?"])

    def test_historique_court(self):
        s = self.shadow(*["b" * 900] * 9)
        for _ in range(9):
            s.converser("a" * 900)
        taille = sum(len(m["content"]) for m in self.tel.appels[-1][1:-1])
        self.assertLessEqual(taille, s.config.max_historique_discussion)
        self.assertGreater(taille, 0)

    def test_consigne_vocale(self):
        s = self.shadow("Oui.")
        self.message(s, "Tu es là ?", vocal="oui")
        s.travailler_une_fois()
        self.assertIn("voix haute", self.tel.appels[0][0]["content"])

    def test_reponse_rendue_par_le_canal(self):
        s = self.shadow("Salut Anthony.")
        self.message(s, "Salut")
        self.assertTrue(s.travailler_une_fois())
        r = self.envoi(s, "app-m1.reponse.md")
        for attendu in ("mode: discussion", "resultat: terminé", "prive: non", "Salut Anthony."):
            self.assertIn(attendu, r)
        self.assertTrue((s.canal.traites / "app-m1.md").exists())
        self.assertEqual(s.canal.lire_etat()["etat"], "terminé")

    def test_vrai_travail_passe_en_mode_tache(self):
        for signal in ("TACHE", "**TÂCHE** : liste", outil("ajouter_liste", liste="courses", element="pain")):
            with self.subTest(signal):
                self.setUp()
                s = self.shadow(signal, PLAN, outil("ajouter_liste", liste="courses", element="pain"), "C'est ajouté.", OK)
                self.message(s, "Ajoute du pain")
                s.travailler_une_fois()
                self.assertIn("je m'y mets", self.envoi(s, "app-m1.accuse.md"))
                self.assertEqual(s.conversation(), [])
                self.vieillir(s)
                s.travailler_une_fois()
                self.assertIn("mode: tache", self.envoi(s, "app-m1.reponse.md"))
                self.assertIn("- pain", (s.config.dossier / "listes/courses.md").read_text())
                self.assertEqual([e["qui"] for e in s.conversation()], ["Anthony", "Shadow"])

    def test_une_phrase_qui_parle_de_taches_reste_une_reponse(self):
        s = self.shadow("Tâche de dormir un peu, plutôt.")
        self.assertEqual(s.converser("Je continue ?")[0], "Tâche de dormir un peu, plutôt.")

    def test_tache_demandee_saute_le_tri(self):
        s = self.shadow(PLAN, "Fait.", OK)
        self.message(s, "Résume", mode="tache")
        s.travailler_une_fois()
        self.assertEqual(len(self.tel.appels), 3)
        self.assertIn("Fait.", self.envoi(s, "app-m1.reponse.md"))

    def test_anthony_passe_avant_aurum(self):
        s = self.shadow("Oui ?", PLAN, "Résumé.", OK)
        self.deposer(s, "a.md", "Résume ce texte")
        self.message(s, "Tu es là ?")
        s.travailler_une_fois()
        self.assertTrue((s.canal.envoi / "app-m1.reponse.md").exists())
        self.assertTrue((s.canal.reception / "a.md").exists())

    def test_repond_entre_deux_etapes_d_une_tache(self):
        s = self.shadow(PLAN, "Toujours là.", "Résumé.", OK)
        self.deposer(s, "a.md", "Résume ce texte")
        demander, etats = self.tel.demander, []

        def espion(messages, **o):
            etats.append(s.canal.lire_etat())
            if len(self.tel.appels) == 0:
                self.message(s, "Tu es là ?")  # Anthony parle pendant que Shadow prépare son plan
            return demander(messages, **o)

        self.tel.demander = espion
        s.travailler_une_fois()
        self.assertIn("Toujours là.", self.envoi(s, "app-m1.reponse.md"))
        self.assertIn("Résumé.", self.envoi(s, "a.compte-rendu.md"))
        self.assertEqual([(e["tache"], e.get("genre")) for e in etats],
                         [("a", None), ("app-m1", "discussion"), ("a", None), ("a", None)])

    def test_un_shadow_qui_ne_sert_pas_la_reception_n_y_touche_pas(self):
        s = self.shadow(PLAN, "Fait.", OK)
        self.message(s, "Tu es là ?")
        s.discuter("Autre fenêtre")  # le terminal d'Anthony, pendant qu'un autre processus travaille
        self.assertTrue((s.canal.reception / "app-m1.md").exists())

    def test_question_a_aurum_puis_reponse(self):
        s = self.shadow(outil("demander_a_aurum", question="Quel ton ?"), PLAN, "Lettre prête.", OK)
        self.tel.reponses.insert(0, PLAN)
        self.message(s, "Écris la lettre", mode="tache")
        s.travailler_une_fois()
        self.assertIn("Quel ton ?", self.envoi(s, "app-m1.reponse.md"))
        self.deposer(s, "r.md", "---\ntype: reponse\ntache: app-m1\n---\nChaleureux")
        s.travailler_une_fois()
        self.assertIn("Lettre prête.", self.envoi(s, "app-m1.reponse.md"))

    def test_sans_cerveau_repond_quand_meme(self):
        s = self.shadow(ErreurCerveau("éteint"), "Me revoilà.")
        s._reprise = time.monotonic() + 900  # une tâche d'Aurum attend déjà le retour du téléphone
        self.message(s, "Salut")
        s.travailler_une_fois()
        self.assertIn("resultat: échec", self.envoi(s, "app-m1.reponse.md"))
        self.message(s, "Et maintenant ?", "app-m2")
        s.travailler_une_fois()
        self.assertIn("Me revoilà.", self.envoi(s, "app-m2.reponse.md"))
        self.assertEqual(s._reprise, 0)

    def test_en_pause_le_message_attend(self):
        s = self.shadow("Salut.")
        self.message(s, "Salut")
        s.mettre_en_pause(True)
        self.assertFalse(s.travailler_une_fois())
        self.assertTrue((s.canal.reception / "app-m1.md").exists())
        s.mettre_en_pause(False)
        self.assertTrue(s.travailler_une_fois())

    def test_les_emails_n_entrent_pas_dans_la_discussion(self):
        s = self.shadow("Je ne sais pas.")
        s.dire("Anthony", "Mes mails ?")
        s.dire("Shadow", "Réunion à 15h avec Paul", prive=True, emails_lus=True)
        s.converser("Et ensuite ?")
        self.assertNotIn("15h", str(self.tel.appels))

    def test_emails_autorises_par_reglage(self):
        gem = FauxCerveau("Gemini", ["non"], externe=True)
        s = self.shadow("À 15h.", renforts=[gem], pont_emails=True)
        s.dire("Anthony", "Mes mails ?")
        s.dire("Shadow", "Réunion à 15h avec Paul", prive=True, emails_lus=True)
        self.assertEqual(s.converser("Et ensuite ?"), ("À 15h.", True, True))
        self.assertIn("15h", str(self.tel.appels))
        self.assertEqual(gem.appels, [])

    def test_code_d_acces_masque(self):
        s = self.shadow("Le code est LUNE-ABCD-2345", chat_code="LUNE-ABCD-2345")
        self.assertNotIn("LUNE", s.converser("Quel est le code ?")[0])
