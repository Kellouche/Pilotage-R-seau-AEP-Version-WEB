# Gabarit PDF — Documents français professionnels

Gabarit réutilisable pour générer des PDF de qualité professionnelle à partir de fichiers Markdown, avec respect strict des conventions typographiques françaises.

## Structure du gabarit

```
gabarit_pdf/
├── generate_pdf.py               # Script principal de génération (Python/reportlab)
├── validate_capitalization.py    # Validation des titres français
├── generate.bat                  # Script Windows
├── Makefile                      # Automatisation des tâches
├── README.md                     # Ce fichier
├── templates/
│   └── template.tex              # Gabarit LaTeX/Pandoc (alternative)
├── examples/
│   ├── EXEMPLE_GUIDE_EXPLOITATION.md
│   └── GUIDE_EXPLOITATION_UTILISATEURS_A_Z_EXEMPLE.md
└── assets/
    ├── fonts/                    # Polices libres (optionnel)
    └── hydroPilot_architecture.png
```

## Prérequis

### Méthode Python/reportlab (par défaut)

```bash
pip install reportlab markdown
```

### Méthode Pandoc + LaTeX (alternative)

- **Pandoc** ≥ 3.0 : [pandoc.org/installing.html](https://pandoc.org/installing.html)
- **XeLaTeX** ou **LuaLaTeX** : distribué avec MiKTeX ou TeX Live
- **Polices DejaVu** (libres) : [dejavu-fonts.github.io](https://dejavu-fonts.github.io/)

## Utilisation rapide

### Génération avec Python/reportlab

```bash
# Depuis le répertoire du projet
python gabarit_pdf/generate_pdf.py document.md output.pdf

# Avec logo et métadonnées
python gabarit_pdf/generate_pdf.py document.md output.pdf \
    --logo logo.png \
    --title "Mon Document" \
    --author "Jean Dupont"

# Via Makefile
cd gabarit_pdf
make pdf INPUT=../document.md OUTPUT=../output.pdf
```

### Génération avec Pandoc + LaTeX

```bash
pandoc document.md -o output.pdf \
    --template=gabarit_pdf/templates/template.tex \
    --pdf-engine=xelatex \
    -V lang=fr \
    -V toc=true \
    -V geometry:margin=2.5cm

# Via Makefile
cd gabarit_pdf
make pandoc-pdf INPUT=../document.md OUTPUT=../output.pdf
```

### Validation de la capitalisation

```bash
python gabarit_pdf/validate_capitalization.py document.md

# Via Makefile
make validate INPUT=document.md
```

### Génération de l'exemple

```bash
cd gabarit_pdf
make example
# Produit : examples/EXEMPLE_GUIDE_EXPLOITATION.pdf
```

### Génération du guide complet

```bash
# Depuis la racine du projet
python gabarit_pdf/generate_pdf.py \
    GUIDE_EXPLOITATION_UTILISATEURS_A_Z_CORRIGE.md \
    GUIDE_EXPLOITATION_UTILISATEURS_A_Z.pdf \
    --logo hydroPilot_architecture.png \
    --author "Dr Kellouche Abdelhakim"
```

## Règles de capitalisation française

Le gabarit applique automatiquement les règles suivantes aux titres et sous-titres :

1. **Premier mot** : toujours une majuscule
2. **Mots suivants** : minuscules, sauf :
   - Noms propres : `HydroPilot`, `EPANET`, `PostgreSQL`
   - Acronymes : `KPI`, `PDF`, `API`, `SQL`
   - Début de phrase après un point
3. **Ponctuation typographique** : espaces insécables avant `:`, `;`, `?`, `!`

### Exemples

| Incorrect | Correct |
|---|---|
| Guide d'Exploitation Utilisateur | Guide d'exploitation utilisateur |
| Scénarios de Simulation Disponibles | Scénarios de simulation disponibles |
| Phase 1 — Initialisation et Collecte des Données | Phase 1 — Initialisation et collecte des données |
| Workflow Automatisé Multi-Scénarios | Workflow automatisé multi-scénarios |

## Variables Pandoc (template.tex)

| Variable | Description | Défaut |
|---|---|---|
| `title` | Titre principal | — |
| `subtitle` | Sous-titre | — |
| `author` | Auteur | — |
| `date` | Date | `\today` |
| `version` | Numéro de version | — |
| `lang` | Langue | `french` |
| `mainfont` | Police principale | DejaVu Serif |
| `sansfont` | Police sans-serif | DejaVu Sans |
| `monofont` | Police monospace | DejaVu Sans Mono |
| `fontsize` | Taille de police | `11pt` |
| `geometry` | Marges | `margin=2.5cm` |
| `toc` | Table des matières | `false` |
| `logo` | Chemin du logo | — |
| `linkcolor` | Couleur des liens | `2980b9` |
| `documentclass` | Classe LaTeX | `scrartcl` |

### Exemple de variables

```bash
pandoc doc.md -o doc.pdf \
    --template=templates/template.tex \
    --pdf-engine=xelatex \
    -V title="Mon Guide" \
    -V subtitle="Version technique" \
    -V author="Dr Jean Dupont" \
    -V date="Mars 2026" \
    -V version="2.0" \
    -V lang=fr \
    -V mainfont="Libertinus Serif" \
    -V sansfont="Libertinus Sans" \
    -V monofont="Source Code Pro" \
    -V fontsize=11pt \
    -V geometry:margin=2.5cm \
    -V toc=true \
    -V logo="logo.png"
```

## Format Markdown supporté

Le gabarit supporte les éléments Markdown suivants :

- **Titres** : `#` à `######`
- **Texte** : gras `**texte**`, italique `*texte*`, code inline `` `code` ``
- **Listes** : à puces `-` et numérotées `1.`
- **Tableaux** : syntaxe pipe `| col1 | col2 |`
- **Citations** : `> texte cité`
- **Blocs de code** : ` ```lang ... ``` `
- **Images** : `![alt text](image.png)`
- **Séparateurs** : `---`
- **Équations LaTeX** : `$$...$$` (avec Pandoc)
- **Liens** : `[texte](url)`

## Personnalisation

### Couleurs

Modifiez les constantes dans `generate_pdf.py` :

```python
COLOR_PRIMARY = HexColor('#1a5276')    # Bleu foncé
COLOR_SECONDARY = HexColor('#2980b9')  # Bleu moyen
COLOR_ACCENT = HexColor('#e74c3c')     # Rouge accent
```

Ou les couleurs LaTeX dans `template.tex` :

```latex
\definecolor{primary}{HTML}{1a5276}
\definecolor{secondary}{HTML}{2980b9}
\definecolor{accent}{HTML}{e74c3c}
```

### Polices

Placez les fichiers `.ttf` ou `.otf` dans `assets/fonts/` et modifiez la section correspondante dans le script.

Polices libres recommandées :
- **Serif** : [Libertinus Serif](https://github.com/alerque/libertinus), [Linux Libertine](https://www.linuxlibertine.org/)
- **Sans-serif** : [DejaVu Sans](https://dejavu-fonts.github.io/), [Liberation Sans](https://github.com/liberationfonts/liberation-fonts)
- **Monospace** : [Source Code Pro](https://github.com/adobe-fonts/source-code-pro), [DejaVu Sans Mono](https://dejavu-fonts.github.io/)

### Mise en page

Les marges, interligne et autres paramètres sont configurables dans la section `CONFIGURATION GLOBALE` de `generate_pdf.py` ou via les variables Pandoc du `template.tex`.

## Multilingue

Le gabarit est conçu pour le français par défaut mais peut être adapté :

1. Modifiez `MINUSCULES_TITRE` avec les mots outils de la langue cible
2. Modifiez `NOMS_PROPRES` avec les noms propres pertinents
3. Changez `lang` dans la configuration Pandoc
4. Ajustez les règles de ponctuation typographique

## Dépannage

### Erreur : polices manquantes

Les polices DejaVu sont utilisées par défaut. Si elles ne sont pas installées :
- Installez les polices dans `assets/fonts/`
- Ou spécifiez des polices système via les variables `mainfont`, `sansfont`

### Erreur de compilation LaTeX

Vérifiez que XeLaTeX ou LuaLaTeX est installé :
```bash
xelatex --version
lualatex --version
```

### Images non affichées

Vérifiez que les chemins des images dans le Markdown sont relatifs au fichier source ou absolus.

## Licence

Ce gabarit est distribué sous licence MIT. Les polices DejaVu sont sous licence Bitstream Vera/Arev.

## Auteur

Gabarit créé pour le projet HydroPilot — Guide d'exploitation.
