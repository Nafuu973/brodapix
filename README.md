# Brodapix

Numérise une image (logo, dessin) en fichier `.PES` pour Brother, dans le navigateur, avec retouches objet par objet. Rien n'est envoyé sur un serveur.

- `index.html` : l'application complète (un seul fichier).
- Moteur de points par défaut : ALDN, écrit pour Brodapix (objets satin, satin fendu, tatami, point droit ; jonctions coupées net ; retouches objet par objet ; projet `.ALDN`).
- Second moteur : [ZigZag](https://github.com/simpsoka/zigzag) (Apache-2.0), embarqué en WebAssembly. Licence et notices : `LICENSE-ZigZag`, `NOTICE-ZigZag`, `THIRD-PARTY-NOTICES-ZigZag.md`.
- Doit être servie en https (GitHub Pages) : ouverte depuis le disque, ZigZag ne démarre pas et le moteur de secours, moins précis, le remplace (ALDN fonctionne dans les deux cas).
