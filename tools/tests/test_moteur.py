"""Tests du moteur de points embarqué dans index.html (moteur ALDN + écriture PES).

Le code JavaScript est extrait de <script id="engine"> et exécuté avec Node.
Sans Node, les tests sont ignorés.
"""
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

RACINE = Path(__file__).resolve().parents[2]
NODE = shutil.which("node")

# Formes de test dessinées en pixels (5 px/mm) : un T, un Y, un X, un anneau fin, un aplat.
SCRIPT = r"""
const fs = require('fs');
const code = fs.readFileSync(process.argv[2], 'utf8');
const {ENGINE, ALDN} = new Function(code + '\n;return {ENGINE, ALDN};')();
const res = 5, W = 500, H = 400, labels = new Int16Array(W * H).fill(-1);
const disque = (cx, cy, r) => { for (let y = Math.floor(cy - r); y <= cy + r; y++) for (let x = Math.floor(cx - r); x <= cx + r; x++)
  if (x >= 0 && y >= 0 && x < W && y < H && (x - cx) ** 2 + (y - cy) ** 2 <= r * r) labels[y * W + x] = 0; };
const trait = (x0, y0, x1, y1, r) => { const n = Math.ceil(Math.hypot(x1 - x0, y1 - y0) * 2);
  for (let i = 0; i <= n; i++) disque(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n, r); };
trait(20, 20, 120, 20, 7); trait(70, 20, 70, 120, 7);                         // T, trait de 3 mm
trait(200, 70, 200, 120, 7); trait(200, 70, 170, 20, 7); trait(200, 70, 230, 20, 7); // Y
trait(280, 20, 360, 120, 7); trait(360, 20, 280, 120, 7);                     // X
for (let a = 0; a < 2 * Math.PI; a += 0.01) disque(440 + 40 * Math.cos(a), 70 + 40 * Math.sin(a), 2.5); // anneau fin
for (let y = 200; y < 380; y++) for (let x = 40; x < 300; x++) labels[y * W + x] = 1;                  // aplat 52 x 36 mm
const r = ALDN.digitize({labels, W, H, res, colors: [{i: 0, pec: 20, on: true}, {i: 1, pec: 5, on: true}],
  F: Object.assign({}, ENGINE.FABRICS.standard, {ul: true, ulSat: 2.0}), dens: 0.4, triple: true, minArea: 0.6});
const pes = Array.from(ENGINE.writePES(r.cmds, r.blocks.map(b => b.pec), 'TEST'));
const chk = ENGINE.check(r.cmds, r.blocks, '260x160');
const def = k => ALDN.defaults(k, ENGINE.FABRICS.standard, 0.4, true);
const sat = r.objects.find(o => o.kind === 'satin'), run = r.objects.find(o => o.kind === 'run'), fill = r.objects.find(o => o.kind === 'fill');
const ok = o => !!(o && ALDN.render(o) && ALDN.render(o).pts.length > 3);
const edits = {
  satin_fill: ok((ALDN.convert(sat, 'fill', def) || [])[0]),
  fill_satin: ok((ALDN.convert(fill, 'satin', def) || [])[0]),
  fill_run: ok((ALDN.convert(fill, 'run', def) || [])[0]),
  run_satin: ok((ALDN.convert(run, 'satin', def) || [])[0]),
  draw_fill: ok(ALDN.fromDraw('fill', [[0, 0], [10, 0], [10, 10], [0, 10]], 0, def)),
  draw_satin: ok(ALDN.fromDraw('satin', [[0, 0], [10, 0], [20, 5]], 3, def)),
  split: (ALDN.split(sat, sat.g.C[Math.floor(sat.g.C.length / 2)]) || []).length === 2,
  select: r.objects[ALDN.nearest(r.objects, sat.g.C[Math.floor(sat.g.C.length / 2)], 3)] === sat,
};
const kinds = {satins: 0, fills: 0, runs: 0}; for (const o of r.objects) kinds[o.kind === 'satin' ? 'satins' : o.kind === 'fill' ? 'fills' : 'runs']++;
process.stdout.write(JSON.stringify({cmds: r.cmds, report: Object.assign(r.report, kinds), alerts: chk.alerts, pes, edits}));
"""

# Encodage PEC minimal pour relire les sauts (même format que PecWriter / notre writePES).
def lire_pec(pes):
    pes = bytes(pes)
    pec = int.from_bytes(pes[8:12], "little")
    nb = pes[pec + 48] + 1
    i = pec + 512 + 16  # en-tête et couleurs (512 octets) puis 16 octets d'en-tête de bloc
    assert nb >= 1
    out = []
    while i < len(pes):
        b = pes[i]
        if b == 0xFF:
            break
        if b == 0xFE:
            i += 3
            out.append(("cc", 0))
            continue
        vals, flags = [], []
        for _ in range(2):
            b = pes[i]
            if b & 0x80:
                v = ((b & 0x0F) << 8) | pes[i + 1]
                if v & 0x800:
                    v -= 0x1000
                flags.append(b & 0x70)
                i += 2
            else:
                v = b - 128 if b > 63 else b
                flags.append(0)
                i += 1
            vals.append(v)
        out.append(("saut" if flags[0] else "point", flags[0]))
    return out


@unittest.skipUnless(NODE, "Node.js absent")
class TestMoteurALDN(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        html = (RACINE / "index.html").read_text(encoding="utf-8")
        m = re.search(r'<script id="engine"[^>]*>(.*?)</script>', html, re.S)
        if not m or "const ALDN" not in m.group(1):
            raise unittest.SkipTest("moteur ALDN absent de index.html")
        with tempfile.TemporaryDirectory() as d:
            moteur = Path(d) / "moteur.js"
            moteur.write_text(m.group(1), encoding="utf-8")
            prog = Path(d) / "test.js"
            prog.write_text(SCRIPT, encoding="utf-8")
            res = subprocess.run([NODE, str(prog), str(moteur)], capture_output=True, text=True, timeout=120, check=True)
        cls.r = json.loads(res.stdout)

    def test_objets_produits(self):
        rep = self.r["report"]
        self.assertGreaterEqual(rep["satins"], 5)
        self.assertGreaterEqual(rep["fills"], 1)
        self.assertGreaterEqual(rep["runs"], 1)  # l'anneau fin en point droit

    def test_pas_trois_couches(self):
        # Règle : aucune piqûre ne traverse 2 couches d'autres objets (tolérance : 2 piqûres).
        self.assertLessEqual(self.r["report"]["layer3"], 2)

    def test_edition(self):
        # conversions de type, dessin à la main, coupe et sélection
        self.assertEqual({k: v for k, v in self.r["edits"].items() if not v}, {})

    def test_aucune_alerte_sur_formes_simples(self):
        self.assertEqual(self.r["alerts"], [])

    def test_longueurs_de_points(self):
        prev = None
        for x, y, f in self.r["cmds"]:
            if f == 0 and prev is not None:
                d = ((x - prev[0]) ** 2 + (y - prev[1]) ** 2) ** 0.5 / 10
                self.assertLessEqual(d, 12.1)
            prev = (x, y) if f in (0, 1) else None

    def test_controles_sans_alerte(self):
        self.assertEqual([a for a in self.r["alerts"] if "piqûres" in a or "12,1" in a], [])

    def test_coupes_seulement_si_demandees(self):
        # Un saut n'est marqué « coupe » (0x20) que si une commande TRIM le précède.
        cmds = self.r["cmds"]
        attendu = []
        cut, init = False, True
        for x, y, f in cmds:
            if f == 2:
                cut = True
                continue
            if f == 1:
                attendu.append(0x20 if (cut and not init) else 0x10)
            cut = False
            init = False
        lus = [fl for k, fl in lire_pec(self.r["pes"]) if k == "saut"]
        self.assertEqual(lus, attendu)
        self.assertIn(0x10, lus)
        self.assertIn(0x20, lus)


if __name__ == "__main__":
    unittest.main()
