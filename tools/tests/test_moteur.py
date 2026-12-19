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
trait(320, 160, 345, 300, 7); trait(345, 300, 370, 160, 7);                   // V : coin aigu
trait(400, 160, 400, 300, 7); trait(400, 300, 480, 300, 7);                   // L : coin droit
const lab0 = labels.slice(); disque(450, 225, 25); for (let i = 0; i < W * H; i++) if (labels[i] === 0 && lab0[i] !== 0) labels[i] = 2; // pastille de 10 mm
const r = ALDN.digitize({labels, W, H, res, colors: [{i: 0, pec: 20, on: true}, {i: 1, pec: 5, on: true}, {i: 2, pec: 7, on: true}],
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
// satin fendu : petite pastille en satin, grand aplat en tatami ; aucun point d'objet au-delà de 7 mm
const rends = r.objects.map(o => ALDN.render(o));
const styles = r.objects.map((o, i) => o.kind === 'fill' ? (rends[i] || {}).style : null).filter(Boolean);
let maxObj = 0; rends.forEach(x => { if (x) for (let i = 1; i < x.pts.length; i++) maxObj = Math.max(maxObj, Math.hypot(x.pts[i][0] - x.pts[i - 1][0], x.pts[i][1] - x.pts[i - 1][1])); });
// coins : la 2e colonne s'arrête au bord de la 1re (zone exclue), et la zone suit un déplacement
const exs = r.objects.filter(o => o.kind === 'satin' && o.g.ex && o.g.ex.length);
const moved = exs.length ? ALDN.translate(exs[0], 5, 0) : null;
const corner = {zones: exs.length, suit: !!(moved && moved.ex && Math.abs(moved.ex[0][0][0] - exs[0].g.ex[0][0][0] - 5) < 0.011)};
const kinds = {satins: 0, fills: 0, runs: 0}; for (const o of r.objects) kinds[o.kind === 'satin' ? 'satins' : o.kind === 'fill' ? 'fills' : 'runs']++;
process.stdout.write(JSON.stringify({cmds: r.cmds, report: Object.assign(r.report, kinds), alerts: chk.alerts, pes, edits, styles, maxObj, corner}));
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

    def test_satin_fendu(self):
        # petite zone pleine : satin fendu (bords nets) ; grande zone : tatami
        self.assertIn("satin", self.r["styles"])
        self.assertIn("tatami", self.r["styles"])

    def test_points_7_mm_maxi(self):
        # les points longs sont fendus : aucun point d'objet au-delà de 7 mm
        self.assertLessEqual(self.r["maxObj"], 7.05)

    def test_coins_nets(self):
        # aux coins, la 2e colonne s'arrête au bord de la 1re, et sa zone exclue suit les déplacements
        self.assertGreaterEqual(self.r["corner"]["zones"], 2)
        self.assertTrue(self.r["corner"]["suit"])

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
