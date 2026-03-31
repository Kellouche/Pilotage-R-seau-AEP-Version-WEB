#!/usr/bin/env python3
"""
Generateur PDF du Guide d'Exploitation HydroPilot A-Z
=====================================================

Lit le fichier Markdown source, applique le template de mise en forme
(gabarit) et produit un PDF professionnel.

Usage:
    python scripts/generate_guide_pdf.py
    python scripts/generate_guide_pdf.py --source GUIDE_EXPLOITATION_UTILISATEURS_A_Z.md
    python scripts/generate_guide_pdf.py --template scripts/guide_template.json

Le template (gabarit) est dans scripts/guide_template.json.
Pour mettre a jour le PDF apres modification du Markdown, relancer ce script.
"""

import json
import os
import re
import sys
import textwrap
from pathlib import Path

from fpdf import FPDF

# ---------------------------------------------------------------------------
# Chemins
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE = PROJECT_ROOT / "GUIDE_EXPLOITATION_UTILISATEURS_A_Z.md"
DEFAULT_TEMPLATE = PROJECT_ROOT / "scripts" / "guide_template.json"
DEFAULT_OUTPUT = PROJECT_ROOT / "GUIDE_EXPLOITATION_UTILISATEURS_A_Z.pdf"

# ---------------------------------------------------------------------------
# Blocs ASCII agrandis (identifies par leur titre dans le Markdown)
# ---------------------------------------------------------------------------
ENLARGED_BLOCK_TITRES = {
    "schema conceptuel global",
    "architecture multi-agents",
    "flux multi-agents",
    "workflow automatique - phase 1",
    "intelligence decisionnelle",
}

# Titres des schemas ASCII qui doivent etre rendus en pleine page / agrandi
SCHEMA_MARKER = "SCHEMA_CONCEPTUEL_GLOBAL"

# ---------------------------------------------------------------------------
# Parsing Markdown
# ---------------------------------------------------------------------------

def parse_markdown(filepath: Path) -> list[dict]:
    """Parse le fichier Markdown en une liste de blocs structures."""
    text = filepath.read_text(encoding="utf-8")
    lines = text.split("\n")

    blocks = []
    i = 0
    while i < len(lines):
        line = lines[i]

        # --- Titres ---
        m = re.match(r'^(#{1,4})\s+(.*)', line)
        if m:
            level = len(m.group(1))
            blocks.append({"type": "heading", "level": level, "text": m.group(2).strip()})
            i += 1
            continue

        # --- Separateur ---
        if re.match(r'^---+\s*$', line):
            blocks.append({"type": "separator"})
            i += 1
            continue

        # --- Bloc code (schemas ASCII, etc.) ---
        if line.strip().startswith("```"):
            lang = line.strip().lstrip("`").strip()
            code_lines = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # skip closing ```
            blocks.append({
                "type": "code",
                "lang": lang,
                "content": "\n".join(code_lines),
            })
            continue

        # --- Image ---
        img_m = re.match(r'^!\[(.*?)\]\((.*?)\)\s*$', line)
        if img_m:
            blocks.append({"type": "image", "alt": img_m.group(1), "src": img_m.group(2)})
            i += 1
            continue

        # --- Citation (blockquote) ---
        if line.startswith(">"):
            quote_lines = []
            while i < len(lines) and lines[i].startswith(">"):
                quote_lines.append(lines[i].lstrip("> ").rstrip())
                i += 1
            blocks.append({"type": "quote", "content": "\n".join(quote_lines)})
            continue

        # --- Tableau ---
        if "|" in line and i + 1 < len(lines) and re.match(r'^[\s|:-]+$', lines[i + 1]):
            table_lines = []
            while i < len(lines) and "|" in lines[i]:
                table_lines.append(lines[i])
                i += 1
            blocks.append({"type": "table", "lines": table_lines})
            continue

        # --- Liste a puces ou enumeree ---
        if re.match(r'^\s*[-*]\s+', line) or re.match(r'^\s*\d+\.\s+', line):
            list_lines = []
            while i < len(lines) and (re.match(r'^\s*[-*]\s+', lines[i]) or
                                       re.match(r'^\s*\d+\.\s+', lines[i])):
                list_lines.append(lines[i])
                i += 1
            blocks.append({"type": "list", "items": list_lines})
            continue

        # --- Paragraphe ---
        if line.strip():
            para_lines = []
            while i < len(lines) and lines[i].strip() and not lines[i].startswith("#") \
                    and not lines[i].strip().startswith("```") \
                    and not lines[i].startswith(">") \
                    and not lines[i].startswith("|") \
                    and not re.match(r'^---+\s*$', lines[i]) \
                    and not re.match(r'^!\[', lines[i]):
                para_lines.append(lines[i])
                i += 1
            blocks.append({"type": "paragraph", "content": " ".join(para_lines)})
            continue

        i += 1

    return blocks


# ---------------------------------------------------------------------------
# Classe PDF personnalisee
# ---------------------------------------------------------------------------

class GuidePDF(FPDF):
    """PDF avec header/footer personnalise et gestion des schemas agrandis."""

    def __init__(self, template: dict, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.template = template
        self.chapter_title = ""
        self.section_title = ""
        self.colors = template.get("colors", {})

    def header(self):
        if self.page_no() <= 1:
            return
        hdr = self.template.get("header", {})
        self.set_font("Helvetica", "I", hdr.get("font_size", 8))
        color = hdr.get("color", [150, 150, 150])
        self.set_text_color(*color)
        self.cell(0, 8, hdr.get("text", ""), align="L")
        self.ln(10)
        self.set_text_color(0, 0, 0)

    def footer(self):
        if self.page_no() <= 1:
            return
        ftr = self.template.get("footer", {})
        self.set_y(-15)
        self.set_font("Helvetica", "I", ftr.get("font_size", 8))
        color = ftr.get("color", [150, 150, 150])
        self.set_text_color(*color)
        self.cell(0, 10, ftr.get("text_left", ""), align="L")
        page_text = ftr.get("text_right", "Page {page}").format(page=self.page_no())
        self.cell(0, 10, page_text, align="R")
        self.set_text_color(0, 0, 0)

    def is_enlarged_block(self, code_content: str) -> str | None:
        """Detecte si un bloc code correspond a un schema a agrandir."""
        content_upper = code_content.upper()
        if "HYDROPILOT" in content_upper and "ARCHITECTURE" in content_upper:
            if "ENTREES" in content_upper or "SIMULATION" in content_upper:
                return "SCHEMA_CONCEPTUEL_GLOBAL"
        if "AGENT" in content_upper and "HYDRAULICIEN" in content_upper:
            return "SCHEMA_MULTI_AGENTS"
        if "COORDINATEUR" in content_upper and "VARIANTES" in content_upper:
            return "SCHEMA_MULTI_AGENTS"
        if "READINESS" in content_upper and "CONFERENCE" in content_upper:
            return "SCHEMA_INTELLIGENCE"
        if "WORKFLOW" in content_upper and "SCENARIO" in content_upper.replace("É", "E"):
            return "SCHEMA_WORKFLOW"
        if "EXTRACTION" in content_upper and "DOCUMENT" in content_upper:
            return "SCHEMA_EXTRACTION"
        if "FEEDBACK" in content_upper and "TERRAIN" in content_upper:
            return "SCHEMA_FEEDBACK"
        return None

    def _get_color(self, key: str, default: list[int]) -> list[int]:
        return self.colors.get(key, default)


# ---------------------------------------------------------------------------
# Rendu des elements
# ---------------------------------------------------------------------------

def render_cover_page(pdf: GuidePDF):
    """Genere la page de couverture."""
    cover = pdf.template.get("cover_page", {})
    pdf.add_page()

    # Espace vertical
    pdf.ln(30)

    # Logo si disponible
    logo_path = PROJECT_ROOT / cover.get("logo_file", "")
    if logo_path.exists():
        try:
            pdf.image(str(logo_path), x=30, w=150)
            pdf.ln(15)
        except Exception:
            pass

    # Titre principal
    pdf.set_font("Helvetica", "B", 32)
    pdf.set_text_color(*pdf._get_color("cover_title", [0, 51, 102]))
    pdf.cell(0, 18, cover.get("title", "HydroPilot"), align="C", new_x="LMARGIN", new_y="NEXT")

    # Sous-titre
    pdf.set_font("Helvetica", "", 16)
    pdf.set_text_color(*pdf._get_color("cover_subtitle", [80, 80, 80]))
    pdf.cell(0, 10, cover.get("subtitle", ""), align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(5)
    pdf.set_draw_color(*pdf._get_color("separator", [200, 200, 200]))
    pdf.line(30, pdf.get_y(), 180, pdf.get_y())
    pdf.ln(8)

    # Meta-informations
    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(60, 60, 60)
    meta_items = [
        f"Auteur & Developpeur : {cover.get('author', '')}",
        cover.get("author_subtitle", ""),
        f"Version du Guide : {cover.get('version', '')}",
        f"Date de Publication : {cover.get('date', '')}",
        f"Perimetre : {cover.get('perimetre', '')}",
    ]
    for item in meta_items:
        if item:
            pdf.cell(0, 7, item, align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(10)
    pdf.set_font("Helvetica", "I", 9)
    pdf.set_text_color(120, 120, 120)
    pdf.multi_cell(0, 5,
        "Systeme d'Aide a la Decision pour l'Exploitation des Reseaux AEP",
        align="C")

    pdf.set_text_color(0, 0, 0)


def render_heading(pdf: GuidePDF, level: int, text: str):
    """Rend un titre."""
    fonts = pdf.template.get("fonts", {}).get("title", {})
    sizes = {
        1: fonts.get("size_h1", 22),
        2: fonts.get("size_h2", 17),
        3: fonts.get("size_h3", 14),
        4: fonts.get("size_h4", 12),
    }
    colors = {
        1: pdf._get_color("title_h1", [0, 51, 102]),
        2: pdf._get_color("title_h2", [0, 76, 153]),
        3: pdf._get_color("title_h3", [51, 51, 51]),
        4: pdf._get_color("title_h3", [51, 51, 51]),
    }
    page_breaks = {
        1: pdf.template.get("rendering", {}).get("page_break_before_h1", True),
        2: pdf.template.get("rendering", {}).get("page_break_before_h2", False),
    }

    size = sizes.get(level, 12)
    color = colors.get(level, [0, 0, 0])

    # Saut de page avant H1
    if page_breaks.get(level, False) and pdf.get_y() > 40:
        pdf.add_page()

    # Espace avant titre
    pdf.ln(6 if level <= 2 else 4)

    # Nettoyer le texte Markdown gras
    clean_text = re.sub(r'\*\*(.*?)\*\*', r'\1', text)
    clean_text = re.sub(r'\*(.*?)\*', r'\1', clean_text)

    pdf.set_font("Helvetica", "B", size)
    pdf.set_text_color(*color)
    pdf.multi_cell(0, size * 0.7 + 2, clean_text, new_x="LMARGIN", new_y="NEXT")

    # Ligne sous H1 et H2
    if level <= 2:
        pdf.set_draw_color(*pdf._get_color("separator", [200, 200, 200]))
        pdf.line(15, pdf.get_y() + 1, 195, pdf.get_y() + 1)
        pdf.ln(3)

    pdf.set_text_color(0, 0, 0)
    pdf.ln(2)


def render_paragraph(pdf: GuidePDF, content: str):
    """Rend un paragraphe avec gestion du gras et italique inline."""
    body = pdf.template.get("fonts", {}).get("body", {})
    font_size = body.get("size", 10)
    line_h = body.get("line_height", 5.5)

    pdf.set_text_color(*pdf._get_color("body_text", [30, 30, 30]))

    # D'abord essayer de rendre comme texte riche
    parts = re.split(r'(\*\*.*?\*\*|\*.*?\*|`.*?`)', content)
    x_start = pdf.get_x()

    for part in parts:
        if part.startswith("**") and part.endswith("**"):
            pdf.set_font("Helvetica", "B", font_size)
            pdf.write(line_h, part[2:-2])
            pdf.set_font("Helvetica", "", font_size)
        elif part.startswith("*") and part.endswith("*") and not part.startswith("**"):
            pdf.set_font("Helvetica", "I", font_size)
            pdf.write(line_h, part[1:-1])
            pdf.set_font("Helvetica", "", font_size)
        elif part.startswith("`") and part.endswith("`"):
            pdf.set_font("Courier", "", font_size - 1)
            pdf.write(line_h, part[1:-1])
            pdf.set_font("Helvetica", "", font_size)
        else:
            pdf.write(line_h, part)

    pdf.ln(line_h + 1)


def render_code_block(pdf: GuidePDF, lang: str, content: str, enlarged: bool = False):
    """Rend un bloc de code/schema ASCII."""
    schema_cfg = pdf.template.get("schema_conceptuel", {})
    rendering = pdf.template.get("rendering", {})

    if enlarged:
        font_size = schema_cfg.get("font_size", 9.5)
        line_h = schema_cfg.get("line_height", 3.8)
        border_color = schema_cfg.get("border_color", [0, 51, 102])
        bg_color = schema_cfg.get("bg_color", [250, 250, 255])
        padding_top = schema_cfg.get("padding_top", 8)
        padding_bottom = schema_cfg.get("padding_bottom", 8)
        full_page = schema_cfg.get("full_page", True)
    else:
        font_size = pdf.template.get("fonts", {}).get("code", {}).get("size_normal", 7.5)
        line_h = font_size * 0.5
        border_color = [200, 200, 200]
        bg_color = pdf._get_color("code_bg", [245, 245, 245])
        padding_top = 3
        padding_bottom = 3
        full_page = False

    lines = content.split("\n")
    max_line_len = max(len(l) for l in lines) if lines else 0

    # Calculer la hauteur necessaire
    block_height = len(lines) * line_h + padding_top + padding_bottom

    # Verifier si on a besoin d'une nouvelle page
    if full_page or block_height + pdf.get_y() > 270:
        if pdf.get_y() > 40:
            pdf.add_page()

    y_start = pdf.get_y()

    # Fond
    pdf.set_fill_color(*bg_color)
    pdf.set_draw_color(*border_color)

    if enlarged:
        # Pleine largeur avec bordure epaisse
        pdf.set_line_width(0.8)
        pdf.rect(13, y_start - 2, 184, block_height + 4, style="DF")
        pdf.set_line_width(0.2)
        x_text = 16
    else:
        pdf.set_line_width(0.3)
        pdf.rect(15, y_start - 1, 180, block_height + 2, style="DF")
        pdf.set_line_width(0.2)
        x_text = 18

    # Rendu du texte
    pdf.set_font("Courier", "", font_size)
    pdf.set_text_color(*pdf._get_color("code_text", [30, 30, 30]))

    for line in lines:
        pdf.set_xy(x_text, pdf.get_y() + (padding_top if lines.index(line) == 0 else 0))
        pdf.cell(0, line_h, line.rstrip(), new_x="LMARGIN", new_y="NEXT")
        padding_top = 0  # Reset apres la premiere ligne

    pdf.ln(padding_bottom + 2)
    pdf.set_text_color(0, 0, 0)


def render_table(pdf: GuidePDF, table_lines: list[str]):
    """Rend un tableau Markdown en PDF."""
    rendering = pdf.template.get("rendering", {})
    font_size = rendering.get("table_font_size", 9)
    padding = rendering.get("table_cell_padding", 2)

    # Parser les lignes du tableau
    rows = []
    for tl in table_lines:
        cells = [c.strip() for c in tl.split("|")]
        # Enlever les cellules vides (avant/apres les |)
        if cells and cells[0] == "":
            cells = cells[1:]
        if cells and cells[-1] == "":
            cells = cells[:-1]
        rows.append(cells)

    if not rows:
        return

    # Ignorer la ligne de separation (---|---)
    if len(rows) > 1 and all(re.match(r'^[\s:-]+$', c) for c in rows[1]):
        rows.pop(1)

    n_cols = max(len(r) for r in rows)
    col_width = (180) / n_cols  # Largeur totale disponible

    # Verifier l'espace
    row_height = font_size + padding * 2
    total_height = len(rows) * row_height
    if pdf.get_y() + total_height > 270:
        pdf.add_page()

    y_start = pdf.get_y()

    for ri, row in enumerate(rows):
        x = 15
        max_h = row_height

        if ri == 0:
            # En-tete
            pdf.set_fill_color(*pdf._get_color("table_header_bg", [0, 76, 153]))
            pdf.set_text_color(*pdf._get_color("table_header_text", [255, 255, 255]))
            pdf.set_font("Helvetica", "B", font_size)
        else:
            if ri % 2 == 0:
                pdf.set_fill_color(*pdf._get_color("table_row_alt", [240, 245, 255]))
            else:
                pdf.set_fill_color(255, 255, 255)
            pdf.set_text_color(30, 30, 30)
            pdf.set_font("Helvetica", "", font_size - 1)

        for ci in range(n_cols):
            cell_text = row[ci] if ci < len(row) else ""
            # Nettoyer le gras Markdown
            cell_text = re.sub(r'\*\*(.*?)\*\*', r'\1', cell_text)
            cell_text = re.sub(r'\*(.*?)\*', r'\1', cell_text)

            pdf.set_xy(x, pdf.get_y())
            pdf.cell(col_width, row_height, cell_text, border=1, fill=True, align="L")
            x += col_width

        pdf.ln(row_height)

    pdf.set_text_color(0, 0, 0)
    pdf.ln(3)


def render_list(pdf: GuidePDF, items: list[str]):
    """Rend une liste a puces."""
    body = pdf.template.get("fonts", {}).get("body", {})
    font_size = body.get("size", 10)
    line_h = body.get("line_height", 5.5)

    pdf.set_text_color(*pdf._get_color("body_text", [30, 30, 30]))
    pdf.set_font("Helvetica", "", font_size)

    for item in items:
        # Determiner le niveau d'indentation
        indent = len(item) - len(item.lstrip())
        indent_mm = indent * 1.5

        # Extraire le contenu
        content = re.sub(r'^\s*[-*]\s+', '', item)
        content = re.sub(r'^\s*\d+\.\s+', '', content)

        bullet = "-" if re.match(r'^\s*[-*]', item) else "."

        pdf.set_x(15 + indent_mm)
        pdf.cell(5, line_h, bullet)
        pdf.set_x(22 + indent_mm)

        # Gerer le gras dans les items
        parts = re.split(r'(\*\*.*?\*\*)', content)
        for part in parts:
            if part.startswith("**") and part.endswith("**"):
                pdf.set_font("Helvetica", "B", font_size)
                pdf.write(line_h, part[2:-2])
                pdf.set_font("Helvetica", "", font_size)
            else:
                pdf.write(line_h, part)
        pdf.ln(line_h + 1)

    pdf.ln(2)


def render_quote(pdf: GuidePDF, content: str):
    """Rend une citation (blockquote)."""
    fonts = pdf.template.get("fonts", {})
    body = fonts.get("body", {})
    font_size = body.get("size", 10)
    line_h = body.get("line_height", 5.5)

    quote_border = pdf._get_color("quote_border", [0, 102, 204])
    quote_bg = pdf._get_color("quote_bg", [240, 248, 255])

    y_start = pdf.get_y()

    # Calculer la hauteur approximative
    content_clean = re.sub(r'\*\*(.*?)\*\*', r'\1', content)
    nb_lines = max(1, len(content_clean) // 80 + 1)
    block_h = nb_lines * line_h + 8

    # Fond
    pdf.set_fill_color(*quote_bg)
    pdf.rect(15, y_start, 180, block_h, style="F")

    # Bordure gauche
    pdf.set_draw_color(*quote_border)
    pdf.set_line_width(1.5)
    pdf.line(15, y_start, 15, y_start + block_h)
    pdf.set_line_width(0.2)

    # Texte
    pdf.set_xy(22, y_start + 3)
    pdf.set_font("Helvetica", "I", font_size - 1)
    pdf.set_text_color(60, 60, 60)

    parts = re.split(r'(\*\*.*?\*\*)', content_clean)
    for part in parts:
        if part.startswith("**") and part.endswith("**"):
            pdf.set_font("Helvetica", "BI", font_size - 1)
            pdf.write(line_h, part[2:-2])
            pdf.set_font("Helvetica", "I", font_size - 1)
        else:
            pdf.write(line_h, part)

    pdf.set_xy(15, y_start + block_h + 3)
    pdf.set_text_color(0, 0, 0)
    pdf.set_font("Helvetica", "", font_size)


def render_image(pdf: GuidePDF, alt: str, src: str):
    """Rend une image si le fichier existe."""
    max_w = pdf.template.get("rendering", {}).get("images_max_width", 170)

    # Resolver le chemin
    img_path = PROJECT_ROOT / src
    if not img_path.exists():
        # Chercher dans d'autres emplacements
        for candidate in [
            PROJECT_ROOT / "docs" / src,
            PROJECT_ROOT / "projects" / src,
        ]:
            if candidate.exists():
                img_path = candidate
                break

    if not img_path.exists():
        # Image manquante - afficher un placeholder
        pdf.set_font("Helvetica", "I", 9)
        pdf.set_text_color(150, 150, 150)
        pdf.cell(0, 6, f"[Image: {alt}]", align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)
        return

    try:
        # Verifier l'espace
        if pdf.get_y() > 220:
            pdf.add_page()

        # Centrer l'image
        pdf.image(str(img_path), x=15, w=max_w)
        pdf.ln(5)

        # Legende
        if alt:
            pdf.set_font("Helvetica", "I", 9)
            pdf.set_text_color(100, 100, 100)
            pdf.cell(0, 5, alt, align="C", new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(0, 0, 0)
            pdf.ln(3)
    except Exception:
        pdf.set_font("Helvetica", "I", 9)
        pdf.set_text_color(150, 150, 150)
        pdf.cell(0, 6, f"[Image non disponible: {alt}]", align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)


def render_separator(pdf: GuidePDF):
    """Rend une ligne de separation."""
    pdf.ln(3)
    pdf.set_draw_color(*pdf._get_color("separator", [200, 200, 200]))
    pdf.line(15, pdf.get_y(), 195, pdf.get_y())
    pdf.ln(5)


def skip_sommaire_block(blocks: list[dict], start_idx: int) -> int:
    """Saute le bloc sommaire (liens internes Markdown)."""
    i = start_idx
    while i < len(blocks):
        b = blocks[i]
        if b["type"] == "list":
            # Verifier si ce sont des liens de sommaire
            is_toc = all(
                re.match(r'^\s*[-*]\s+\[', item) for item in b["items"]
            )
            if is_toc:
                i += 1
                continue
        if b["type"] == "paragraph":
            # Paragraphes entre les listes du sommaire
            if b["content"].startswith("- [") or "Guide Utilisateur" in b["content"] or "Annexe Technique" in b["content"]:
                i += 1
                continue
        break
    return i


# ---------------------------------------------------------------------------
# Generateur principal
# ---------------------------------------------------------------------------

def generate_pdf(source: Path, template_path: Path, output: Path):
    """Genere le PDF a partir du Markdown et du template."""
    # Charger le template
    with open(template_path, "r", encoding="utf-8") as f:
        template = json.load(f)

    # Parser le Markdown
    blocks = parse_markdown(source)

    # Initialiser le PDF
    page_cfg = template.get("page", {})
    pdf = GuidePDF(
        template=template,
        orientation=page_cfg.get("orientation", "P"),
        unit=page_cfg.get("unit", "mm"),
        format=page_cfg.get("format", "A4"),
    )

    margins = page_cfg.get("margins", {})
    pdf.set_auto_page_break(
        auto=True,
        margin=margins.get("bottom", 20),
    )
    pdf.set_left_margin(margins.get("left", 15))
    pdf.set_right_margin(margins.get("right", 15))

    # Page de couverture
    render_cover_page(pdf)

    # Contenu principal
    in_sommaire = False
    i = 0
    while i < len(blocks):
        block = blocks[i]
        btype = block["type"]

        # Detecter le debut du sommaire
        if btype == "heading" and "sommaire" in block["text"].lower():
            in_sommaire = True
            render_heading(pdf, block["level"], block["text"])
            i += 1
            continue

        # Fin du sommaire (quand on rencontre Introduction ou un separateur apres le sommaire)
        if in_sommaire and btype == "heading" and "sommaire" not in block["text"].lower():
            in_sommaire = False

        # Saute le sommaire (liens internes)
        if in_sommaire:
            if btype == "list":
                is_toc = all(
                    re.match(r'^\s*[-*]\s+\[', item) for item in block["items"]
                )
                if is_toc:
                    i += 1
                    continue
            if btype == "paragraph" and ("Partie" in block["content"] or "[" in block["content"]):
                i += 1
                continue
            if btype == "heading" and "partie" in block["text"].lower():
                i += 1
                continue
            i += 1
            continue

        # Rendu normal
        if btype == "heading":
            render_heading(pdf, block["level"], block["text"])

        elif btype == "paragraph":
            render_paragraph(pdf, block["content"])

        elif btype == "code":
            enlarged = pdf.is_enlarged_block(block["content"])
            render_code_block(pdf, block.get("lang", ""), block["content"], enlarged=bool(enlarged))

        elif btype == "image":
            render_image(pdf, block["alt"], block["src"])

        elif btype == "table":
            render_table(pdf, block["lines"])

        elif btype == "list":
            render_list(pdf, block["items"])

        elif btype == "quote":
            render_quote(pdf, block["content"])

        elif btype == "separator":
            render_separator(pdf)

        i += 1

    # Sauvegarder
    pdf.output(str(output))
    print(f"PDF genere: {output}")
    print(f"  Pages: {pdf.pages_count}")
    print(f"  Taille: {output.stat().st_size / 1024:.1f} KB")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    import argparse

    parser = argparse.ArgumentParser(
        description="Genere le PDF du Guide HydroPilot a partir du Markdown"
    )
    parser.add_argument(
        "--source", "-s",
        type=Path, default=DEFAULT_SOURCE,
        help=f"Fichier Markdown source (defaut: {DEFAULT_SOURCE})"
    )
    parser.add_argument(
        "--template", "-t",
        type=Path, default=DEFAULT_TEMPLATE,
        help=f"Fichier template JSON (defaut: {DEFAULT_TEMPLATE})"
    )
    parser.add_argument(
        "--output", "-o",
        type=Path, default=DEFAULT_OUTPUT,
        help=f"Fichier PDF de sortie (defaut: {DEFAULT_OUTPUT})"
    )

    args = parser.parse_args()

    if not args.source.exists():
        print(f"ERREUR: Fichier source introuvable: {args.source}")
        sys.exit(1)

    if not args.template.exists():
        print(f"ERREUR: Fichier template introuvable: {args.template}")
        sys.exit(1)

    generate_pdf(args.source, args.template, args.output)


if __name__ == "__main__":
    main()
