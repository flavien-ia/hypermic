"""Essai de l'envoi par mail, avec un faux Brevo sur cet ordinateur : rien ne sort.

    uv run python scripts/essai_mail.py

1. réglage : clé refusée, rien n'est gardé ; acceptée (mail d'essai à soi), elle va au coffre et jamais dans config.json ;
2. envoi : expéditeur, réponse, copie à soi, texte accentué et document Word intacts, `{{` séparés ;
3. adresses fausses, objet ou mail vide : refusés, rien ne part ;
4. chaque refus de Brevo donne une phrase claire, sans la clé ;
5. suivi : un mail accepté puis perdu est signalé, un mail arrivé ne l'est pas ;
6. par la page : la clé ne revient jamais, le journal ne l'écrit pas, rien sans le jeton ;
7. changement d'adresse puis réglage retiré : le coffre est vidé ;
8. le vrai coffre du système garde, rend et oublie un secret d'essai.
"""
import os
import base64
import http.server
import io
import json
import logging
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["HYPERMIC_LANGUE"] = "fr"  # les textes attendus sont en français, quel que soit l'ordinateur
from hypermic import config, courriel, rangement, systeme, vue  # noqa: E402

BONNE = "xkeysib-cle-dessai"
recus, evenements, refus = [], [], []


class FauxBrevo(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def rendre(self, code, d):
        corps = json.dumps(d).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(corps)))
        self.end_headers()
        self.wfile.write(corps)

    def do_POST(self):
        corps = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.headers["api-key"] != BONNE:
            return self.rendre(401, {"code": "unauthorized", "message": "Key not found"})
        if refus:
            return self.rendre(*refus[0])
        assert self.path == "/v3/smtp/email", self.path
        recus.append(corps)
        self.rendre(201, {"messageId": f"<{len(recus)}@essai>"})

    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        self.rendre(200, {"events": [e for e in evenements if e["messageId"] == q["messageId"][0]]})


def refuse(f, *args):
    try:
        f(*args)
    except courriel.ErreurMail as e:
        assert BONNE not in str(e)
        return str(e)
    raise AssertionError(f"aurait dû être refusé : {args}")


vrai_coffre = systeme.ecrire_secret, systeme.lire_secret, systeme.effacer_secret
coffre = {}
systeme.ecrire_secret = lambda n, c, v: coffre.__setitem__((n, c), v)
systeme.lire_secret = lambda n, c: coffre.get((n, c))
systeme.effacer_secret = lambda n, c: coffre.pop((n, c), None)
journal = io.StringIO()
logging.getLogger("hypermic").addHandler(logging.StreamHandler(journal))
logging.getLogger("hypermic").setLevel(logging.DEBUG)

assert courriel.API.startswith("https://")
with tempfile.TemporaryDirectory() as d, http.server.ThreadingHTTPServer(("127.0.0.1", 0), FauxBrevo) as faux:
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    courriel.API = f"http://127.0.0.1:{faux.server_address[1]}/v3"
    config.RACINE, config.SORTIE, config.NOM = Path(d), Path(d) / "visios", "Zoé Essai"
    (Path(d) / "config.json").write_text('{"nom": "Zoé Essai"}', encoding="utf-8")
    v = config.SORTIE / "2026-12" / "2026-12-01 10h00 - Point"
    v.mkdir(parents=True)
    (v / rangement.TRANSCRIPTION).write_text('---\ndate: 2026-12-01\nvoix: ["Moi"]\n---\n\n# Point\n\n**Moi** (00:00:00) : Très bien.\n', encoding="utf-8")

    assert "refuse cette clé" in refuse(courriel.regler, "zoe@exemple.fr", "xkeysib-mauvaise")
    assert "clé SMTP" in refuse(courriel.regler, "zoe@exemple.fr", "xsmtpsib-abc")
    refuse(courriel.regler, "zoe@", BONNE), refuse(courriel.regler, "zoe@exemple.fr", "xkeysib-é"), refuse(courriel.regler, "zoe@exemple.fr", "")
    assert not coffre and not recus and not courriel.etat()["regle"]
    courriel.regler(" zoe@exemple.fr ", f" {BONNE}\n")
    ecrit = (Path(d) / "config.json").read_text(encoding="utf-8")
    assert BONNE not in ecrit and json.loads(ecrit)["nom"] == "Zoé Essai" and list(coffre.values()) == [BONNE], ecrit
    assert recus[-1]["to"] == [{"email": "zoe@exemple.fr"}] and "bcc" not in recus[-1]
    print("1. réglage vérifié par un mail d'essai, clé au coffre seulement : ok")

    texte = "Bonjour à tous,\r\nle gabarit {{nom}} {% if %} {{{x}}}\n12 000 €, dès lundi."
    courriel.envoyer("paul@exemple.fr, claire@exemple.fr;paul@exemple.fr", "Compte rendu :\r\nété {{", texte, ("Compte rendu été.docx", b"PK\x03\x04octets"))
    m, soi = recus[-1], {"email": "zoe@exemple.fr", "name": "Zoé Essai"}
    assert m["sender"] == soi and m["replyTo"] == soi and m["bcc"] == [{"email": "zoe@exemple.fr"}]
    assert m["to"] == [{"email": "paul@exemple.fr"}, {"email": "claire@exemple.fr"}] and m["subject"] == "Compte rendu : été { {", m
    assert m["textContent"] == "Bonjour à tous,\nle gabarit { {nom}} { % if %} { { {x}}}\n12 000 €, dès lundi." and "{{" not in m["textContent"], m
    assert m["attachment"][0]["name"] == "Compte rendu été.docx" and base64.b64decode(m["attachment"][0]["content"]) == b"PK\x03\x04octets"
    print("2. mail complet, copie à soi, gabarits neutralisés : ok")

    n = len(recus)
    for a in ("", "paul", "paul@exemple", "a@b.fr>\r\n<x@y.fr", ",".join(f"a{i}@b.fr" for i in range(21))):
        refuse(courriel.envoyer, a, "Objet", "texte")
    refuse(courriel.envoyer, "paul@exemple.fr", "  ", "texte"), refuse(courriel.envoyer, "paul@exemple.fr", "Objet", " \n")
    assert len(recus) == n
    print("3. adresses fausses, objet ou mail vide : ok")

    for code, rep, attendu in (
            (401, {"code": "unauthorized", "message": "We have detected you are using an unrecognised IP address 1.2.3.4"}, "bloque cet ordinateur"),
            (403, {"code": "permission_denied", "message": "no"}, "Emails transactionnels"),
            (400, {"code": "not_enough_credits", "message": "no"}, "limite d'envois"), (429, {}, "Trop d'envois"),
            (400, {"code": "invalid_parameter", "message": "Sending has been rejected because the sender you used is not valid"}, "pas encore validée"),
            (502, {}, "souci"), (400, {"code": "x", "message": "Detail"}, "Detail")):
        refus[:] = [(code, rep)]
        assert attendu in refuse(courriel.envoyer, "paul@exemple.fr", "Objet", "texte"), (code, attendu)
    refus.clear()
    bonne_adresse, courriel.API = courriel.API, "http://127.0.0.1:9/v3"
    assert "injoignable" in refuse(courriel.envoyer, "paul@exemple.fr", "Objet", "texte")
    courriel.API = bonne_adresse
    print("4. refus de Brevo traduits : ok")

    evenements += [{"messageId": "<a@x>", "event": "requests", "email": "p@e.fr"}, {"messageId": "<a@x>", "event": "error", "email": "p@e.fr", "reason": "sender invalid"},
                   {"messageId": "<b@x>", "event": "delivered", "email": "p@e.fr"}]
    assert courriel.suivi("<a@x>") == {"echecs": [{"adresse": "p@e.fr", "raison": "sender invalid"}]}
    assert courriel.suivi("<b@x>") == courriel.suivi("n'importe quoi") == {"echecs": []}
    print("5. mail perdu après coup signalé : ok")

    page = vue.Vue(jeton="essai").demarrer()

    def appel(chemin, corps=None, jeton="essai"):
        q = urllib.request.Request(f"http://127.0.0.1:{page.port}{chemin}", headers={"X-Jeton": jeton},
                                   data=None if corps is None else json.dumps(corps).encode())
        try:
            with urllib.request.urlopen(q) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()
    code, rep = appel("/api/mail")
    assert code == 200 and json.loads(rep) == {"regle": True, "adresse": "zoe@exemple.fr"}, rep
    envoi = {"id": f"2026-12/{v.name}", "a": "paul@exemple.fr", "objet": "Point", "texte": "Relu. " + "x" * 200_000, "word": True, "transcription": True}
    n = len(recus)
    assert appel("/api/mail/envoyer", envoi, jeton="faux")[0] == 403 and len(recus) == n
    code, rep = appel("/api/mail/envoyer", envoi)
    assert code == 200 and len(recus) == n + 1 and json.loads(rep)["message"], rep
    assert recus[-1]["textContent"].startswith("Relu. xxx")
    zipfile.ZipFile(io.BytesIO(base64.b64decode(recus[-1]["attachment"][0]["content"]))).testzip()
    assert appel("/api/mail/envoyer", {**envoi, "a": "paul"})[0] == 400
    assert len(json.loads(appel("/api/mail/suivi?message=" + urllib.parse.quote("<a@x>"))[1])["echecs"]) == 1
    assert "envoyée par mail" in journal.getvalue() and BONNE not in journal.getvalue() and "Relu." not in journal.getvalue()
    print("6. envoi par la page, rien sans jeton, clé jamais montrée : ok")

    courriel.regler("zoe@autre.fr", BONNE)
    assert list(coffre) == [(courriel.SECRET, "zoe@autre.fr")]
    assert json.loads(appel("/api/mail/reglage", {"oublier": True})[1])["regle"] is False and not coffre
    assert "pas encore réglé" in refuse(courriel.envoyer, "paul@exemple.fr", "Objet", "texte")
    print("7. adresse changée, réglage retiré, coffre vidé : ok")
    faux.shutdown()

systeme.ecrire_secret, systeme.lire_secret, systeme.effacer_secret = vrai_coffre
NOM = "HyperMic essai"
try:
    systeme.ecrire_secret(NOM, "zoe@exemple.fr", 'a "b" c\\d')
    assert systeme.lire_secret(NOM, "zoe@exemple.fr") == 'a "b" c\\d'
    assert systeme.lire_secret(NOM, "autre@exemple.fr") is None
finally:
    systeme.effacer_secret(NOM, "zoe@exemple.fr")
assert systeme.lire_secret(NOM, "zoe@exemple.fr") is None
print("8. coffre du système : gardé, rendu, oublié : ok")
print("Tout est bon.")
