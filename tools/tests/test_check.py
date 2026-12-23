import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import check  # noqa: E402

STYLE = "body{color:red}"
SCRIPT = "var a=1;"


def page(csp_extra="", corps="", style=STYLE, script=SCRIPT):
    csp = ("default-src 'none'; script-src %s; style-src %s; connect-src 'none'; object-src 'none'; "
           "base-uri 'none'; form-action 'none'%s") % (check.empreinte(script), check.empreinte(style), csp_extra)
    return ('<!DOCTYPE html><html><head><meta charset="utf-8">\n'
            '<meta http-equiv="Content-Security-Policy" content="%s"></head><body>%s'
            '<style>%s</style><script>%s</script></body></html>') % (csp, corps, style, script)


class TestCheck(unittest.TestCase):
    def test_page_saine(self):
        self.assertEqual(check.verifier(page()), [])

    def test_index_du_depot(self):
        index = check.RACINE / "index.html"
        if index.is_file():
            self.assertEqual(check.verifier(index.read_text(encoding="utf-8")), [])

    def test_reseau_ia_seulement(self):
        # connect-src : rien, ou l'adresse fixe de l'IA ; toute autre adresse est refusée
        ia = page().replace("connect-src 'none'", "connect-src https://baidu-unlimited-svg.hf.space")
        self.assertEqual(check.verifier(ia), [])
        autre = page().replace("connect-src 'none'", "connect-src https://exemple.hf.space")
        self.assertTrue(any("connect-src" in e for e in check.verifier(autre)))
        deux = page().replace("connect-src 'none'", "connect-src https://baidu-unlimited-svg.hf.space https://exemple.com")
        self.assertTrue(any("connect-src" in e for e in check.verifier(deux)))

    def test_csp_absente(self):
        self.assertIn("CSP absente", check.verifier("<html><body>x</body></html>"))

    def test_unsafe_inline(self):
        self.assertTrue(any("trop large" in e for e in check.verifier(page("; img-src 'unsafe-inline'"))))

    def test_script_modifie(self):
        h = page().replace(SCRIPT, "var a=2;")
        self.assertIn("script en ligne sans empreinte dans la CSP", check.verifier(h))

    def test_gestionnaire_et_style_en_ligne(self):
        e = check.verifier(page(corps='<b onclick="x()" style="color:red">a</b>'))
        self.assertIn("gestionnaire on…= en ligne", e)
        self.assertIn("attribut style= en ligne", e)

    def test_lien_externe_et_noopener(self):
        e = check.verifier(page(corps='<a href="https://exemple.fr" target="_blank">x</a>'))
        self.assertIn("lien target= sans rel=noopener", e)
        self.assertTrue(any(x.startswith("lien externe") for x in e))

    def test_lien_instagram_autorise(self):
        e = check.verifier(page(corps='<a href="https://www.instagram.com/nafuu.raw/" target="_blank" rel="noopener noreferrer">x</a>'))
        self.assertEqual(e, [])

    def test_link_icone_locale_ok(self):
        self.assertEqual(check.verifier(page(corps='<link rel="icon" href="favicon.svg"><link rel="manifest" href="manifest.webmanifest">')), [])

    def test_link_feuille_de_style_refusee(self):
        self.assertTrue(check.verifier(page(corps='<link rel="stylesheet" href="a.css">')))

    def test_link_icone_externe_refusee(self):
        self.assertTrue(check.verifier(page(corps='<link rel="icon" href="https://exemple.org/i.png">')))

    def test_balise_interdite(self):
        self.assertIn("balise interdite : <iframe>", check.verifier(page(corps='<iframe src="x"></iframe>')))

    def test_secret(self):
        self.assertIn("motif ressemblant à un secret", check.verifier(page(script="var k='ghp_" + "a" * 30 + "';")))


if __name__ == "__main__":
    unittest.main()
