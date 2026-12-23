"""Contrôle de sécurité de Brodapix : python3 -I tools/check.py [fichier.html]

Sortie 0 si tout est bon, 1 sinon. Aucune dépendance (bibliothèque standard seulement).
"""
import base64
import hashlib
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
TAILLE_MAX = 12 * 1024 * 1024
LICENCES = ("LICENSE-ZigZag", "NOTICE-ZigZag", "THIRD-PARTY-NOTICES-ZigZag.md")
SECRETS = re.compile(r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|sk-[A-Za-z0-9]{32,}")
SITE = "https://nafuu973.github.io/brodapix/"
RELS_OK = ("icon", "apple-touch-icon", "manifest", "canonical")
CONNECT_OK = ("'none'", "https://baidu-unlimited-svg.hf.space")
LIENS_OK = re.compile(r"https://(www\.instagram\.com|wa\.me|api\.whatsapp\.com|pay\.lydia-app\.com)/")
BALISES_INTERDITES = ("iframe", "object", "embed", "form", "base", "frame")


def empreinte(texte):
    return "'sha256-" + base64.b64encode(hashlib.sha256(texte.encode("utf-8")).digest()).decode() + "'"


def blocs(html):
    """Retourne (styles, scripts exécutés) : le texte exact des blocs en ligne."""
    styles = re.findall(r"<style>(.*?)</style>", html, re.S)
    scripts = [m.group(2) for m in re.finditer(r"<script([^>]*)>(.*?)</script>", html, re.S) if "text/plain" not in m.group(1)]
    return styles, scripts


def sans_blocs(html):
    """Le HTML sans le contenu des blocs <style> et <script> : reste le balisage."""
    return re.sub(r"<(style|script)([^>]*)>.*?</\1>", r"<\1\2></\1>", html, flags=re.S)


def verifier(html):
    erreurs = []
    if len(html.encode("utf-8")) > TAILLE_MAX:
        erreurs.append("fichier trop gros (plus de 12 Mo)")
    m = re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)"', html)
    if not m:
        erreurs.append("CSP absente")
        csp = ""
    else:
        csp = m.group(1)
    for interdit in ("unsafe-inline", "'unsafe-eval'", "*", "data: http", "http:"):
        if interdit in csp.replace("wasm-unsafe-eval", ""):
            erreurs.append("CSP trop large : " + interdit)
    for exigee in ("default-src 'none'", "object-src 'none'", "base-uri 'none'", "form-action 'none'"):
        if csp and exigee not in csp:
            erreurs.append("CSP incomplète : " + exigee)
    # réseau : rien, ou seulement l'IA de redessin (adresse fixe, validée par le propriétaire du dépôt)
    m2 = re.search(r"connect-src ([^;]*)", csp)
    if csp and (not m2 or m2.group(1).strip() not in CONNECT_OK):
        erreurs.append("CSP : connect-src doit être 'none' ou " + CONNECT_OK[1])
    if csp:
        styles, scripts = blocs(html)
        for s in scripts:
            if empreinte(s) not in csp:
                erreurs.append("script en ligne sans empreinte dans la CSP")
        for s in styles:
            if empreinte(s) not in csp:
                erreurs.append("style en ligne sans empreinte dans la CSP")
    balisage = sans_blocs(html)
    if re.search(r"<[^>]+\son[a-z]+\s*=", balisage, re.I):
        erreurs.append("gestionnaire on…= en ligne")
    if re.search(r"<[^>]+\sstyle\s*=", balisage, re.I):
        erreurs.append("attribut style= en ligne")
    for t in BALISES_INTERDITES:
        if re.search(r"<" + t + r"[\s>]", balisage, re.I):
            erreurs.append("balise interdite : <" + t + ">")
    if re.search(r"<script[^>]+\ssrc\s*=", balisage, re.I):
        erreurs.append("script externe")
    for tag in re.findall(r"<a\s[^>]*>", balisage, re.I):
        if "target=" in tag and "noopener" not in tag:
            erreurs.append("lien target= sans rel=noopener")
        if re.search(r'href\s*=\s*["\']https?:', tag, re.I) and not LIENS_OK.match(re.search(r'href\s*=\s*["\']([^"\']*)', tag, re.I).group(1)):
            erreurs.append("lien externe : " + tag[:80])
    if re.search(r'(?:src|action)\s*=\s*["\']https?:', balisage, re.I) or re.search(r'<(?!a\s|link\s)[^>]*\shref\s*=\s*["\']https?:', balisage, re.I):
        erreurs.append("ressource externe dans le balisage")
    for tag in re.findall(r"<link\s[^>]*>", balisage, re.I):
        rel = re.search(r'rel\s*=\s*["\']([^"\']*)', tag, re.I)
        href = re.search(r'href\s*=\s*["\']([^"\']*)', tag, re.I)
        if not rel or rel.group(1).lower() not in RELS_OK or not href:
            erreurs.append("balise <link> non autorisée : " + tag[:80])
        elif re.match(r"[a-z]+:", href.group(1), re.I) and not href.group(1).startswith(SITE):
            erreurs.append("<link> vers un autre site : " + href.group(1)[:80])
    # on ignore les gros blocs base64 (polices, WebAssembly) pour la recherche de secrets
    if SECRETS.search(re.sub(r"[A-Za-z0-9+/=]{2000,}", "", html)):
        erreurs.append("motif ressemblant à un secret")
    return erreurs


def main(argv):
    fichier = Path(argv[1]) if len(argv) > 1 else RACINE / "index.html"
    erreurs = verifier(fichier.read_text(encoding="utf-8"))
    dossier = fichier.resolve().parent
    for m in re.finditer(r'<link\s[^>]*href\s*=\s*["\']([^"\'#?]+)', sans_blocs(fichier.read_text(encoding="utf-8")), re.I):
        h = m.group(1)
        h = h[len(SITE):] if h.startswith(SITE) else h
        if h and not re.match(r"[a-z]+:", h, re.I) and not (dossier / h).is_file():
            erreurs.append("fichier référencé introuvable : " + h)
    og = re.search(r'property="og:image" content="([^"]+)"', fichier.read_text(encoding="utf-8"))
    if og and og.group(1).startswith(SITE) and not (dossier / og.group(1)[len(SITE):]).is_file():
        erreurs.append("image de partage introuvable : " + og.group(1))
    if len(argv) <= 1:
        for nom in LICENCES:
            if not (dossier / nom).is_file():
                erreurs.append("licence manquante : " + nom)
    for e in sorted(set(erreurs)):
        print("ERREUR :", e)
    if not erreurs:
        print("OK :", fichier.name)
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
