# Brodapix

Convertit une image (logo, dessin) en fichier `.PES` pour Brother, dans le navigateur. Rien n'est envoyé sur un serveur.

- `index.html` : l'application complète (un seul fichier).
- Moteur de points : [ZigZag](https://github.com/simpsoka/zigzag) (Apache-2.0), embarqué en WebAssembly. Licence et notices : `LICENSE-ZigZag`, `NOTICE-ZigZag`, `THIRD-PARTY-NOTICES-ZigZag.md`.
- Doit être servie en https (GitHub Pages) : ouverte depuis le disque, le moteur de secours, moins précis, est utilisé.
