#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Vérificateur du profil de l'organisation Grimoire du Cœur.

Contrôle deux choses, sans aucune dépendance (bibliothèque standard seulement) :

  * les fichiers SVG de ``profile/assets`` (XML bien formé, racine <svg>) ;
  * les liens de ``profile/README.md`` (ancres, fichiers locaux, liens externes).

Utilisation ::

    python -B .github/scripts/verifier_profil.py [svg|liens|tout]
                                                 [--racine CHEMIN] [--hors-ligne]

  svg            valide uniquement les SVG ;
  liens          vérifie uniquement les liens du README ;
  tout           fait les deux (valeur par défaut) ;
  --racine       racine du dépôt (par défaut : deux niveaux au-dessus du script) ;
  --hors-ligne   en mode « liens », aucune requête HTTP : seuls les contrôles
                 locaux sont faits (ancres, ressources du dépôt, chemins relatifs).

Codes de sortie : 0 tout est bon ; 1 au moins un lien cassé ou un SVG invalide ;
2 erreur d'usage ou de configuration (README ou racine introuvable).

Politique des statuts HTTP (requêtes GET séquentielles, délai de 20 s, au plus
64 Kio de corps lus, jamais de HEAD) :

  +-----------------------------------+------------------------------------------+
  | Réponse                           | Verdict                                  |
  +-----------------------------------+------------------------------------------+
  | 2xx                               | OK                                       |
  | 404, 410, autre 4xx (hors 401,    | CASSÉ, sans nouvel essai                 |
  | 403, 429)                         |                                          |
  | DNS, connexion, TLS, délai dépassé| CASSÉ après 3 essais (pauses 2 s, 5 s)   |
  | 5xx                               | CASSÉ après 3 essais (pauses 2 s, 5 s)   |
  | 429                               | jusqu'à 3 essais (Retry-After, max 30 s),|
  |                                   | puis AVERTISSEMENT                       |
  | 401, 403                          | un nouvel essai, puis AVERTISSEMENT      |
  +-----------------------------------+------------------------------------------+

Un AVERTISSEMENT ne modifie jamais le code de sortie.

Hôtes à « soft-404 » (la page répond 200 même pour une ressource absente, on
interroge donc une API ou on lit le contenu) :

  * raw.githubusercontent.com/Grimoire-du-Coeur/.github/main/... : aucun accès
    réseau, le fichier doit exister dans le dépôt local, casse exacte comprise ;
  * Discord (discord.gg, discord.com/invite) : API /api/v10/invites/<code> ;
  * MangaDex (mangadex.org/group/<uuid>) : API /group/<uuid>, réponse JSON
    "result":"ok" exigée ;
  * img.shields.io : le <title> du badge est lu (« not found », « invalid »,
    « widget disabled » = cassé ; « inaccessible », « unresponsive »,
    « rate limited » = avertissement).

Sous GitHub Actions (GITHUB_ACTIONS=true), des annotations ::error:: et
::warning:: sont émises ; si GITHUB_STEP_SUMMARY est défini, un récapitulatif
Markdown y est ajouté. Le script n'écrit jamais dans le dépôt.
"""

import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

SVG_NS_RACINE = "{http://www.w3.org/2000/svg}svg"
USER_AGENT = "verifier-profil/1.0 (+https://github.com/Grimoire-du-Coeur/.github)"
DELAI_REQUETE = 20
MAX_CORPS = 65536
PAUSES = (2, 5)
RETRY_AFTER_MAX = 30
SAFE_QUOTE = "/:?=&%#+@,;~!$'()*[]-._"

RE_MARKDOWN = re.compile(r"""\]\(\s*<?([^)\s>]+)>?(?:\s+"[^"]*")?\s*\)""")
RE_HTML_DOUBLE = re.compile(r"""\b(?:href|src)\s*=\s*"([^"]+)\"""")
RE_HTML_SIMPLE = re.compile(r"""\b(?:href|src)\s*=\s*'([^']+)'""")
RE_ANCRES = re.compile(r"""\b(?:name|id)\s*=\s*"([^"]+)\"""")
RE_RAW = re.compile(
    r"^https://raw\.githubusercontent\.com/Grimoire-du-Coeur/\.github/main/(.+)$"
)
RE_DISCORD = re.compile(
    r"^https?://(?:www\.)?(?:discord\.gg|discord(?:app)?\.com/invite)/([A-Za-z0-9-]+)"
)
RE_MANGADEX = re.compile(r"^https?://mangadex\.org/group/([0-9a-f-]{36})")
RE_SHIELDS = re.compile(r"^https?://img\.shields\.io/")
RE_TITRE = re.compile(r"<title[^>]*>(.*?)</title>", re.DOTALL | re.IGNORECASE)

OK, AVERT, CASSE, IGNORE = "OK", "AVERT.", "CASSÉ", "IGNORÉ"


class Rapport:
    """Collecte les problèmes pour les annotations et le récapitulatif."""

    def __init__(self):
        self.problemes = []  # (niveau, cible, reason)
        self.svg_ok = 0
        self.svg_erreurs = 0
        self.liens_ok = 0
        self.liens_cassés = 0
        self.liens_avert = 0


def en_actions():
    return os.environ.get("GITHUB_ACTIONS", "").lower() == "true"


def echapper_annotation(texte):
    return texte.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def annoter(niveau, message, **params):
    if not en_actions():
        return
    options = ",".join("%s=%s" % (k, v) for k, v in params.items())
    print("::%s %s::%s" % (niveau, options, echapper_annotation(message)))


# --------------------------------------------------------------------------
# SVG
# --------------------------------------------------------------------------

def verifier_svg(racine, rapport):
    dossier = racine / "profile" / "assets"
    fichiers = sorted(dossier.glob("*.svg")) if dossier.is_dir() else []
    if not fichiers:
        msg = "aucun SVG trouvé dans profile/assets"
        print("ERREUR %s" % msg)
        annoter("error", msg, file="profile/assets")
        rapport.svg_erreurs += 1
        rapport.problemes.append((CASSE, "profile/assets", msg))
        return
    for chemin in fichiers:
        nom = "profile/assets/" + chemin.name
        erreur, ligne, col = None, None, None
        try:
            if chemin.stat().st_size == 0:
                erreur = "fichier vide"
            else:
                arbre = ET.parse(str(chemin))
                if arbre.getroot().tag != SVG_NS_RACINE:
                    erreur = "racine inattendue : %s (attendu : %s)" % (
                        arbre.getroot().tag, SVG_NS_RACINE)
        except ET.ParseError as e:
            pos = getattr(e, "position", None)
            if pos:
                ligne, col = pos
            erreur = "XML mal formé : %s" % e
        except OSError as e:
            erreur = "lecture impossible : %s" % e
        if erreur:
            print("ERREUR %s : %s" % (nom, erreur))
            params = {"file": nom}
            if ligne is not None:
                params["line"] = ligne
                params["col"] = col
            annoter("error", "%s : %s" % (nom, erreur), **params)
            rapport.svg_erreurs += 1
            rapport.problemes.append((CASSE, nom, erreur))
        else:
            print("OK     %s" % nom)
            rapport.svg_ok += 1


# --------------------------------------------------------------------------
# Extraction des liens
# --------------------------------------------------------------------------

def numero_ligne(texte, position):
    return texte.count("\n", 0, position) + 1


def extraire_liens(texte):
    """Retourne [(url, ligne)] dédoublonnés, première occurrence conservée."""
    trouves = []
    for regex in (RE_MARKDOWN, RE_HTML_DOUBLE, RE_HTML_SIMPLE):
        for m in regex.finditer(texte):
            trouves.append((m.start(1), m.group(1)))
    trouves.sort()
    vus, resultat = set(), []
    for position, brut in trouves:
        valeur = html.unescape(brut).strip()
        if not valeur or valeur in vus:
            continue
        vus.add(valeur)
        resultat.append((valeur, numero_ligne(texte, position)))
    return resultat


def existe_casse_exacte(base, parties):
    """Vrai si base/parties existe avec la casse exacte (Windows insensible)."""
    courant = Path(base)
    for partie in parties:
        if partie in ("", "."):
            continue
        if partie == "..":
            return False
        try:
            if partie not in os.listdir(str(courant)):
                return False
        except OSError:
            return False
        courant = courant / partie
    return courant.is_file()


def sans_requete(chemin):
    return chemin.split("#", 1)[0].split("?", 1)[0]


# --------------------------------------------------------------------------
# Requêtes HTTP
# --------------------------------------------------------------------------

def requete(url):
    """Un GET. Retourne (code, corps, retry_after, erreur)."""
    req = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=DELAI_REQUETE) as rep:
            code = rep.getcode()
            corps = rep.read(MAX_CORPS) if 200 <= code < 300 else b""
            return code, corps, None, None
    except urllib.error.HTTPError as e:
        ra = None
        try:
            ra = e.headers.get("Retry-After")
        except Exception:
            pass
        try:
            e.close()
        except Exception:
            pass
        return e.code, b"", ra, None
    except Exception as e:  # DNS, connexion, TLS, délai, URL invalide...
        return None, b"", None, "%s: %s" % (type(e).__name__, e)


def pause_retry_after(valeur):
    try:
        return max(0, min(int(str(valeur).strip()), RETRY_AFTER_MAX))
    except (TypeError, ValueError):
        return 5


def juger(url):
    """Applique la politique de statuts. Retourne (niveau, raison, code, corps)."""
    essai = 0
    while True:
        essai += 1
        code, corps, ra, err = requete(url)
        if code is not None and 200 <= code < 300:
            return OK, "HTTP %d" % code, code, corps
        if code in (401, 403):
            if essai < 2:
                time.sleep(2)
                continue
            return AVERT, "accès refusé (HTTP %d), non vérifiable" % code, code, b""
        if code == 429:
            if essai < 3:
                time.sleep(pause_retry_after(ra))
                continue
            return AVERT, "trop de requêtes (HTTP 429)", code, b""
        if code is None or code >= 500:
            if essai < 3:
                time.sleep(PAUSES[essai - 1])
                continue
            if code is None:
                return CASSE, "erreur réseau après 3 essais (%s)" % err, None, b""
            return CASSE, "erreur serveur HTTP %d après 3 essais" % code, code, b""
        # 404, 410, autres 4xx, 3xx non suivie : pas de nouvel essai
        return CASSE, "HTTP %d" % code, code, b""


def verifier_discord(code_invit):
    niveau, raison, code, _ = juger("https://discord.com/api/v10/invites/" + code_invit)
    if code == 404:
        return CASSE, "invitation Discord expirée ou inexistante"
    return niveau, raison


def verifier_mangadex(uuid):
    niveau, raison, code, corps = juger("https://api.mangadex.org/group/" + uuid)
    if niveau != OK:
        return niveau, raison
    try:
        donnees = json.loads(corps.decode("utf-8", errors="replace"))
    except ValueError:
        return AVERT, "réponse MangaDex non JSON"
    if isinstance(donnees, dict) and donnees.get("result") == "ok":
        return OK, "groupe MangaDex valide"
    return CASSE, "groupe MangaDex invalide (result != ok)"


def verifier_shields(url_requete):
    niveau, raison, code, corps = juger(url_requete)
    if niveau != OK:
        return niveau, raison
    m = RE_TITRE.search(corps.decode("utf-8", errors="replace"))
    titre = html.unescape(m.group(1)).strip().lower() if m else ""
    for mot in ("not found", "invalid", "widget disabled"):
        if mot in titre:
            return CASSE, "badge invalide (« %s »)" % titre
    for mot in ("inaccessible", "unresponsive", "rate limited"):
        if mot in titre:
            return AVERT, "badge indisponible (« %s »)" % titre
    return OK, "badge valide"


def verifier_raw(racine, chemin_brut):
    chemin = urllib.parse.unquote(sans_requete(chemin_brut))
    if existe_casse_exacte(racine, chemin.split("/")):
        return OK, "fichier présent dans le dépôt"
    return CASSE, "fichier absent du dépôt (casse exacte) : %s" % chemin


def verifier_externe(racine, url, hors_ligne):
    """Retourne (niveau, raison) pour une URL http(s) ; None si ignorée."""
    m = RE_RAW.match(url)
    if m:
        return verifier_raw(racine, m.group(1))
    if hors_ligne:
        return IGNORE, "hors ligne : requête HTTP non effectuée"
    m = RE_DISCORD.match(url)
    if m:
        return verifier_discord(m.group(1))
    m = RE_MANGADEX.match(url)
    if m:
        return verifier_mangadex(m.group(1))
    requete_url = url_de_requete(url)
    if RE_SHIELDS.match(url):
        return verifier_shields(requete_url)
    niveau, raison, _, _ = juger(requete_url)
    return niveau, raison


def url_de_requete(url):
    sans_fragment = url.split("#", 1)[0]
    return urllib.parse.quote(sans_fragment, safe=SAFE_QUOTE)


# --------------------------------------------------------------------------
# Liens
# --------------------------------------------------------------------------

def verifier_liens(racine, readme, hors_ligne, rapport):
    with open(str(readme), "r", encoding="utf-8") as f:
        texte = f.read()
    liens = extraire_liens(texte)
    if not liens:
        msg = "aucun lien extrait de profile/README.md"
        print("ERREUR %s" % msg)
        annoter("error", msg, file="profile/README.md")
        rapport.liens_cassés += 1
        rapport.problemes.append((CASSE, "profile/README.md", msg))
        return
    ancres = set(RE_ANCRES.findall(texte))
    profil = racine / "profile"
    cache = {}  # URL de requête -> (niveau, raison)

    for url, ligne in liens:
        if url.startswith("#"):
            if url[1:] in ancres:
                niveau, raison = OK, "ancre présente"
            else:
                niveau, raison = CASSE, "ancre introuvable (name/id absent)"
        elif re.match(r"^https?://", url, re.IGNORECASE):
            cle = url_de_requete(url)
            if cle not in cache:
                cache[cle] = verifier_externe(racine, url, hors_ligne)
            niveau, raison = cache[cle]
        elif re.match(r"^(mailto|tel|data):", url, re.IGNORECASE):
            niveau, raison = IGNORE, "schéma non vérifié"
        else:
            chemin = urllib.parse.unquote(sans_requete(url))
            base = racine if chemin.startswith("/") else profil
            if existe_casse_exacte(base, chemin.lstrip("/").split("/")):
                niveau, raison = OK, "chemin relatif présent"
            else:
                niveau, raison = CASSE, "chemin relatif introuvable"

        print("%-6s %s — %s [README.md:%d]" % (niveau, url, raison, ligne))
        cible = "profile/README.md:%d" % ligne
        if niveau == OK:
            rapport.liens_ok += 1
        elif niveau == CASSE:
            rapport.liens_cassés += 1
            rapport.problemes.append((CASSE, "%s (%s)" % (url, cible), raison))
            annoter("error", "%s : %s" % (url, raison),
                    file="profile/README.md", line=ligne)
        elif niveau == AVERT:
            rapport.liens_avert += 1
            rapport.problemes.append((AVERT, "%s (%s)" % (url, cible), raison))
            annoter("warning", "%s : %s" % (url, raison),
                    file="profile/README.md", line=ligne)


# --------------------------------------------------------------------------
# Récapitulatif et point d'entrée
# --------------------------------------------------------------------------

def ecrire_recapitulatif(rapport, mode):
    chemin = os.environ.get("GITHUB_STEP_SUMMARY")
    if not chemin:
        return
    lignes = ["## Vérification du profil", ""]
    if mode in ("svg", "tout"):
        lignes.append("- SVG : %d valides, %d en erreur" % (rapport.svg_ok, rapport.svg_erreurs))
    if mode in ("liens", "tout"):
        lignes.append("- Liens : %d valides, %d cassés, %d avertissements" % (
            rapport.liens_ok, rapport.liens_cassés, rapport.liens_avert))
    if rapport.problemes:
        lignes += ["", "| Niveau | Cible | Raison |", "| --- | --- | --- |"]
        for niveau, cible, raison in rapport.problemes:
            cellule = lambda s: s.replace("|", "\\|").replace("\n", " ")
            lignes.append("| %s | %s | %s |" % (niveau, cellule(cible), cellule(raison)))
    try:
        with open(chemin, "a", encoding="utf-8") as f:
            f.write("\n".join(lignes) + "\n")
    except OSError as e:
        print("Récapitulatif non écrit : %s" % e, file=sys.stderr)


def main(argv=None):
    for flux in (sys.stdout, sys.stderr):
        try:
            flux.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    parseur = argparse.ArgumentParser(
        description="Vérifie les SVG et les liens du profil de l'organisation.")
    parseur.add_argument("mode", nargs="?", default="tout",
                         choices=("svg", "liens", "tout"),
                         help="svg, liens ou tout (défaut : tout)")
    parseur.add_argument("--racine", default=None,
                         help="racine du dépôt (défaut : deux niveaux au-dessus du script)")
    parseur.add_argument("--hors-ligne", action="store_true",
                         help="mode liens : aucune requête HTTP, contrôles locaux seulement")
    args = parseur.parse_args(argv)

    racine = Path(args.racine) if args.racine else Path(__file__).resolve().parents[2]
    try:
        racine = racine.resolve()
    except OSError:
        pass
    if not racine.is_dir():
        print("Erreur : racine introuvable : %s" % racine, file=sys.stderr)
        return 2
    readme = racine / "profile" / "README.md"
    if not readme.is_file():
        print("Erreur : README introuvable : %s" % readme, file=sys.stderr)
        return 2

    rapport = Rapport()
    if args.mode in ("svg", "tout"):
        verifier_svg(racine, rapport)
    if args.mode in ("liens", "tout"):
        verifier_liens(racine, readme, args.hors_ligne, rapport)

    if args.mode in ("liens", "tout"):
        total = rapport.liens_ok + rapport.liens_cassés + rapport.liens_avert
        print("%d liens vérifiés, %d cassés, %d avertissements" % (
            total, rapport.liens_cassés, rapport.liens_avert))
    if args.mode in ("svg", "tout"):
        print("%d SVG valides, %d en erreur" % (rapport.svg_ok, rapport.svg_erreurs))
    ecrire_recapitulatif(rapport, args.mode)
    return 1 if (rapport.svg_erreurs or rapport.liens_cassés) else 0


if __name__ == "__main__":
    sys.exit(main())
