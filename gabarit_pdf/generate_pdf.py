#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gabarit de génération PDF professionnel à partir de Markdown
Conforme aux conventions typographiques françaises.

Usage:
    python generate_pdf.py input.md [output.pdf] [--logo logo.png] [--title "Titre"]

Dépendances:
    pip install reportlab markdown

Auteur: Gabarit HydroPilot
Licence: MIT
"""

import re
import os
import sys
import argparse
from io import BytesIO
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm, cm
from reportlab.lib.colors import HexColor, black, white, Color
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    Image, PageBreak, KeepTogether, HRFlowable, Flowable
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdfcanvas

# ============================================================
# CONFIGURATION GLOBALE
# ============================================================

# Couleurs du thème
COLOR_PRIMARY = HexColor('#1a5276')
COLOR_SECONDARY = HexColor('#2980b9')
COLOR_ACCENT = HexColor('#e74c3c')
COLOR_TEXT = HexColor('#2c3e50')
COLOR_LIGHT_BG = HexColor('#eaf2f8')
COLOR_CODE_BG = HexColor('#f0f2f4')
COLOR_TABLE_HEADER = HexColor('#1a5276')
COLOR_TABLE_ALT = HexColor('#f5f7fa')
COLOR_BORDER = HexColor('#bdc3c7')
COLOR_GREEN = HexColor('#27ae60')
COLOR_ORANGE = HexColor('#e67e22')
COLOR_RED = HexColor('#c0392b')

# Polices
FONT_REGULAR = 'Helvetica'
FONT_BOLD = 'Helvetica-Bold'
FONT_ITALIC = 'Helvetica-Oblique'
FONT_BOLD_ITALIC = 'Helvetica-BoldOblique'
FONT_MONO = 'Courier'

# Pages
PAGE_W, PAGE_H = A4
MARGIN_LEFT = 20 * mm
MARGIN_RIGHT = 20 * mm
MARGIN_TOP = 22 * mm
MARGIN_BOTTOM = 22 * mm

# ============================================================
# ENREGISTREMENT DES POLICES
# ============================================================

def register_fonts():
    """Enregistre les polices personnalisées si disponibles."""
    font_dirs = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets', 'fonts'),
        'C:/Windows/Fonts',
    ]

    font_map = {
        'CustomSans': ['DejaVuSans.ttf', 'arial.ttf'],
        'CustomSans-Bold': ['DejaVuSans-Bold.ttf', 'arialbd.ttf'],
        'CustomSans-Oblique': ['DejaVuSans-Oblique.ttf', 'ariali.ttf'],
        'CustomSerif': ['DejaVuSerif.ttf', 'times.ttf'],
        'CustomSerif-Bold': ['DejaVuSerif-Bold.ttf', 'timesbd.ttf'],
        'CustomMono': ['DejaVuSansMono.ttf', 'consolas.ttf', 'cour.ttf'],
    }

    for font_name, filenames in font_map.items():
        for d in font_dirs:
            for fn in filenames:
                path = os.path.join(d, fn)
                if os.path.exists(path):
                    try:
                        pdfmetrics.registerFont(TTFont(font_name, path))
                        break
                    except Exception:
                        continue


# ============================================================
# RÈGLES DE CAPITALISATION FRANÇAISE
# ============================================================

MINUSCULES_TITRE = {
    'le', 'la', 'les', 'l', 'un', 'une', 'des', 'du', 'de', 'au', 'aux',
    'et', 'ou', 'ni', 'en', 'à', 'a', 'd', 's', 'n', 'par', 'pour',
    'avec', 'sans', 'sur', 'sous', 'entre', 'dans', 'vers', 'chez',
    'contre', 'après', 'avant', 'depuis', 'pendant', 'selon', 'via',
    'mais', 'donc', 'or', 'car', 'ce', 'ces', 'cet', 'cette',
    'son', 'sa', 'ses', 'leur', 'leurs', 'mon', 'ma', 'mes',
    'ton', 'ta', 'tes', 'notre', 'nos', 'votre', 'vos',
    'qui', 'que', 'quoi', 'dont', 'où', 'quel', 'quelle',
    'quels', 'quelles', 'si', 'quand', 'comme',
}

NOMS_PROPRES = {
    'HydroPilot', 'EPANET', 'EPyT', 'Flask', 'PostgreSQL',
    'SQLAlchemy', 'Power BI', 'Python', 'Dijkstra', 'KPI',
    'CSV', 'PDF', 'HTML', 'CSS', 'API', 'REST', 'SQL',
    'JSON', 'XML', 'HTTP', 'HTTPS', 'URL', 'URI', 'GUI',
    'IP', 'TCP', 'UDP', 'DNS', 'DHCP', 'LAN', 'WAN',
    'Matplotlib', 'Pillow', 'ReportLab', 'Fpdf2', 'Pandoc',
    'LaTeX', 'XeLaTeX', 'LuaLaTeX', 'KOMA-Script',
    'MiKTeX', 'TeX Live', 'Markdown', 'UTF-8',
    'NF EN 805', 'Hazen-Williams', 'Darcy-Weisbach', 'Bernoulli',
    'Star Schema', 'VFD', 'PRV', 'DN', 'ICC', 'NC',
    'AKID_LOTFI13', 'AKID_LOTFI13_Base',
}


def capitalize_title_fr(text):
    """Applique les règles de capitalisation française aux titres."""
    if not text or text.strip() == '':
        return text

    words = text.split()
    result = []

    for i, word in enumerate(words):
        stripped = word.strip('.,;:!?()[]{}«»""\'\"')
        prefix = word[:len(word) - len(word.lstrip('.,;:!?()[]{}«»""\'\"'))]
        suffix = word[len(stripped) + len(prefix):]

        lower_stripped = stripped.lower()

        if not stripped:
            result.append(word)
            continue

        is_nom_propre = False
        for np in NOMS_PROPRES:
            if stripped.lower() == np.lower() or stripped == np:
                stripped = np
                is_nom_propre = True
                break

        if not is_nom_propre and stripped.isupper() and len(stripped) > 1:
            is_nom_propre = True

        if not is_nom_propre and len(stripped) > 1 and stripped[0].isupper() and stripped[1:].islower():
            if stripped not in MINUSCULES_TITRE:
                is_nom_propre = True

        if is_nom_propre:
            result.append(prefix + stripped + suffix)
        elif i == 0:
            result.append(prefix + stripped.capitalize() + suffix)
        elif lower_stripped in MINUSCULES_TITRE:
            result.append(prefix + lower_stripped + suffix)
        else:
            result.append(prefix + stripped.capitalize() + suffix)

    return ' '.join(result)


def fix_titles_in_markdown(md_text):
    """Applique la capitalisation française à tous les titres du Markdown."""
    lines = md_text.split('\n')
    result = []
    for line in lines:
        match = re.match(r'^(#{1,6})\s+(.*)', line)
        if match:
            level = match.group(1)
            title = match.group(2)
            title = ' '.join(title.split())
            fixed_title = capitalize_title_fr(title)
            result.append(f'{level} {fixed_title}')
        else:
            result.append(line)
    return '\n'.join(result)


# ============================================================
# PARSING MARKDOWN → STRUCTURE
# ============================================================

class MarkdownDocument:
    """Représentation structurée du document Markdown."""

    def __init__(self):
        self.title = ''
        self.subtitle = ''
        self.author = ''
        self.version = ''
        self.date = ''
        self.elements = []
        self.toc_entries = []

    def parse(self, md_text, base_dir='.'):
        """Parse le texte Markdown en structure."""
        lines = md_text.split('\n')
        i = 0
        in_code_block = False
        code_block_content = []
        code_lang = ''

        while i < len(lines):
            line = lines[i]

            # Bloc de code
            if line.strip().startswith('```'):
                if in_code_block:
                    self.elements.append({
                        'type': 'code',
                        'lang': code_lang,
                        'content': '\n'.join(code_block_content)
                    })
                    code_block_content = []
                    in_code_block = False
                else:
                    in_code_block = True
                    code_lang = line.strip()[3:].strip()
                i += 1
                continue

            if in_code_block:
                code_block_content.append(line)
                i += 1
                continue

            # Titres
            heading_match = re.match(r'^(#{1,6})\s+(.*)', line)
            if heading_match:
                level = len(heading_match.group(1))
                title = heading_match.group(2).strip()
                title = re.sub(r'<[^>]+>', '', title)
                title = re.sub(r'\*\*(.+?)\*\*', r'\1', title)
                title = re.sub(r'\*(.+?)\*', r'\1', title)
                self.elements.append({
                    'type': 'heading',
                    'level': level,
                    'text': title
                })
                i += 1
                continue

            # Tableau
            if '|' in line and line.strip().startswith('|') and i + 1 < len(lines) and re.match(r'^\|[\s\-:|]+\|', lines[i + 1]):
                table_rows = []
                header_cells = [c.strip() for c in line.strip().strip('|').split('|')]
                table_rows.append(header_cells)
                i += 2
                while i < len(lines) and '|' in lines[i] and lines[i].strip().startswith('|'):
                    cells = [c.strip() for c in lines[i].strip().strip('|').split('|')]
                    while len(cells) < len(header_cells):
                        cells.append('')
                    table_rows.append(cells[:len(header_cells)])
                    i += 1
                self.elements.append({
                    'type': 'table',
                    'rows': table_rows
                })
                continue

            # Citation
            if line.strip().startswith('>'):
                quote_lines = []
                while i < len(lines) and lines[i].strip().startswith('>'):
                    quote_lines.append(lines[i].strip().lstrip('>').strip())
                    i += 1
                self.elements.append({
                    'type': 'blockquote',
                    'content': ' '.join(quote_lines)
                })
                continue

            # Séparateur horizontal
            if re.match(r'^\s*[-*_]{3,}\s*$', line):
                self.elements.append({'type': 'hr'})
                i += 1
                continue

            # Image
            img_match = re.match(r'^!\[([^\]]*)\]\(([^)]+)\)', line.strip())
            if img_match:
                alt_text = img_match.group(1)
                src = img_match.group(2)
                self.elements.append({
                    'type': 'image',
                    'alt': alt_text,
                    'src': src
                })
                i += 1
                continue

            # Liste
            list_match = re.match(r'^(\s*)[-*+]\s+(.*)', line)
            if list_match:
                items = []
                indent = len(list_match.group(1))
                while i < len(lines):
                    lm = re.match(r'^(\s*)[-*+]\s+(.*)', lines[i])
                    if lm and len(lm.group(1)) == indent:
                        items.append(lm.group(2).strip())
                        i += 1
                    elif lm and len(lm.group(1)) > indent:
                        items[-1] += '\n' + lines[i].strip().lstrip('-*+').strip()
                        i += 1
                    else:
                        break
                self.elements.append({
                    'type': 'list',
                    'items': items
                })
                continue

            # Liste numérotée
            num_match = re.match(r'^(\s*)\d+[.)]\s+(.*)', line)
            if num_match:
                items = []
                while i < len(lines):
                    nm = re.match(r'^(\s*)\d+[.)]\s+(.*)', lines[i])
                    if nm:
                        items.append(nm.group(2).strip())
                        i += 1
                    else:
                        break
                self.elements.append({
                    'type': 'numbered_list',
                    'items': items
                })
                continue

            # Paragraphe
            if line.strip():
                para_lines = []
                while i < len(lines) and lines[i].strip() \
                        and not lines[i].strip().startswith('#') \
                        and not lines[i].strip().startswith('```') \
                        and not lines[i].strip().startswith('|') \
                        and not lines[i].strip().startswith('>') \
                        and not re.match(r'^!\[', lines[i].strip()) \
                        and not re.match(r'^[-*+]\s', lines[i].strip()) \
                        and not re.match(r'^\d+[.)]\s', lines[i].strip()) \
                        and not re.match(r'^\s*[-*_]{3,}\s*$', lines[i]):
                    para_lines.append(lines[i].strip())
                    i += 1
                text = ' '.join(para_lines)
                if text:
                    self.elements.append({
                        'type': 'paragraph',
                        'content': text
                    })
                continue

            i += 1

        return self


# ============================================================
# CONSTRUCTION PDF AVEC REPORTLAB
# ============================================================

class PDFTemplate:
    """Gabarit PDF professionnel avec conventions typographiques françaises."""

    def __init__(self, output_path, title='', author='', logo_path=None):
        self.output_path = output_path
        self.title = title
        self.author = author
        self.logo_path = logo_path
        self.toc_entries = []
        self.current_section = ''
        self.current_subsection = ''

        register_fonts()
        self._setup_styles()

    def _setup_styles(self):
        """Configure tous les styles de paragraphe."""
        self.styles = getSampleStyleSheet()

        self.styles.add(ParagraphStyle(
            'CoverTitle',
            fontName=FONT_BOLD,
            fontSize=26,
            leading=32,
            textColor=COLOR_PRIMARY,
            alignment=TA_CENTER,
            spaceAfter=6 * mm,
        ))

        self.styles.add(ParagraphStyle(
            'CoverSubtitle',
            fontName=FONT_REGULAR,
            fontSize=15,
            leading=20,
            textColor=COLOR_SECONDARY,
            alignment=TA_CENTER,
            spaceAfter=4 * mm,
        ))

        self.styles.add(ParagraphStyle(
            'Heading1FR',
            fontName=FONT_BOLD,
            fontSize=18,
            leading=24,
            textColor=COLOR_PRIMARY,
            spaceBefore=10 * mm,
            spaceAfter=5 * mm,
            keepWithNext=True,
        ))

        self.styles.add(ParagraphStyle(
            'Heading2FR',
            fontName=FONT_BOLD,
            fontSize=14,
            leading=19,
            textColor=COLOR_PRIMARY,
            spaceBefore=7 * mm,
            spaceAfter=4 * mm,
            keepWithNext=True,
        ))

        self.styles.add(ParagraphStyle(
            'Heading3FR',
            fontName=FONT_BOLD,
            fontSize=12,
            leading=16,
            textColor=COLOR_SECONDARY,
            spaceBefore=5 * mm,
            spaceAfter=3 * mm,
            keepWithNext=True,
        ))

        self.styles.add(ParagraphStyle(
            'Heading4FR',
            fontName=FONT_BOLD,
            fontSize=10.5,
            leading=14,
            textColor=COLOR_TEXT,
            spaceBefore=4 * mm,
            spaceAfter=2 * mm,
            keepWithNext=True,
        ))

        self.styles.add(ParagraphStyle(
            'Heading5FR',
            fontName=FONT_BOLD_ITALIC,
            fontSize=10,
            leading=13,
            textColor=COLOR_TEXT,
            spaceBefore=3 * mm,
            spaceAfter=2 * mm,
            keepWithNext=True,
        ))

        self.styles.add(ParagraphStyle(
            'BodyFR',
            fontName=FONT_REGULAR,
            fontSize=10,
            leading=13.5,
            textColor=COLOR_TEXT,
            alignment=TA_JUSTIFY,
            spaceAfter=2 * mm,
        ))

        self.styles.add(ParagraphStyle(
            'BodyBoldFR',
            fontName=FONT_BOLD,
            fontSize=10,
            leading=13.5,
            textColor=COLOR_TEXT,
            alignment=TA_JUSTIFY,
            spaceAfter=2 * mm,
        ))

        self.styles.add(ParagraphStyle(
            'QuoteFR',
            fontName=FONT_ITALIC,
            fontSize=9.5,
            leading=13,
            textColor=HexColor('#444444'),
            alignment=TA_JUSTIFY,
            leftIndent=12 * mm,
            rightIndent=8 * mm,
            spaceBefore=2 * mm,
            spaceAfter=2 * mm,
        ))

        self.styles.add(ParagraphStyle(
            'CodeFR',
            fontName=FONT_MONO,
            fontSize=6.5,
            leading=8.5,
            textColor=COLOR_TEXT,
            backColor=COLOR_CODE_BG,
            spaceBefore=1.5 * mm,
            spaceAfter=1.5 * mm,
            leftIndent=3 * mm,
            rightIndent=3 * mm,
        ))

        self.styles.add(ParagraphStyle(
            'CaptionFR',
            fontName=FONT_ITALIC,
            fontSize=8.5,
            leading=11,
            textColor=HexColor('#666666'),
            alignment=TA_CENTER,
            spaceBefore=1.5 * mm,
            spaceAfter=4 * mm,
        ))

        self.styles.add(ParagraphStyle(
            'FooterStyle',
            fontName=FONT_REGULAR,
            fontSize=7.5,
            leading=10,
            textColor=HexColor('#888888'),
            alignment=TA_CENTER,
        ))

        self.styles.add(ParagraphStyle(
            'HeaderStyle',
            fontName=FONT_ITALIC,
            fontSize=7.5,
            leading=10,
            textColor=HexColor('#888888'),
            alignment=TA_RIGHT,
        ))

        self.styles.add(ParagraphStyle(
            'TableHeaderFR',
            fontName=FONT_BOLD,
            fontSize=8,
            leading=10.5,
            textColor=white,
            alignment=TA_CENTER,
        ))

        self.styles.add(ParagraphStyle(
            'TableCellFR',
            fontName=FONT_REGULAR,
            fontSize=7.5,
            leading=10,
            textColor=COLOR_TEXT,
            alignment=TA_LEFT,
        ))

        self.styles.add(ParagraphStyle(
            'ListItemFR',
            fontName=FONT_REGULAR,
            fontSize=10,
            leading=13.5,
            textColor=COLOR_TEXT,
            alignment=TA_JUSTIFY,
            leftIndent=10 * mm,
            bulletIndent=5 * mm,
            spaceAfter=1 * mm,
        ))

    def _clean_inline(self, text):
        """Nettoie et convertit le markup inline en balises reportlab."""
        text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
        text = re.sub(r'\*(.+?)\*', r'<i>\1</i>', text)
        text = re.sub(r'`(.+?)`',
                      r'<font face="Courier" size="7.5" color="#c0392b">\1</font>',
                      text)
        text = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'<u>\1</u>', text)
        return text

    def _make_table(self, table_data):
        """Crée un objet Table reportlab stylisé."""
        if not table_data or len(table_data) < 1:
            return None

        header = table_data[0]
        rows = table_data[1:] if len(table_data) > 1 else []

        n_cols = len(header)
        avail_width = PAGE_W - MARGIN_LEFT - MARGIN_RIGHT
        col_width = avail_width / n_cols

        header_cells = []
        for cell in header:
            p = Paragraph(self._clean_inline(cell),
                          self.styles['TableHeaderFR'])
            header_cells.append(p)

        data = [header_cells]
        for ri, row in enumerate(rows):
            row_cells = []
            for cell in row:
                p = Paragraph(self._clean_inline(cell),
                              self.styles['TableCellFR'])
                row_cells.append(p)
            data.append(row_cells)

        col_widths = [col_width] * n_cols
        table = Table(data, colWidths=col_widths, repeatRows=1)

        style_cmds = [
            ('BACKGROUND', (0, 0), (-1, 0), COLOR_TABLE_HEADER),
            ('TEXTCOLOR', (0, 0), (-1, 0), white),
            ('FONTNAME', (0, 0), (-1, 0), FONT_BOLD),
            ('FONTSIZE', (0, 0), (-1, 0), 8),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 3.5 * mm),
            ('TOPPADDING', (0, 0), (-1, 0), 3 * mm),
            ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('FONTNAME', (0, 1), (-1, -1), FONT_REGULAR),
            ('FONTSIZE', (0, 1), (-1, -1), 7.5),
            ('BOTTOMPADDING', (0, 1), (-1, -1), 2.5 * mm),
            ('TOPPADDING', (0, 1), (-1, -1), 2 * mm),
            ('LEFTPADDING', (0, 0), (-1, -1), 2.5 * mm),
            ('RIGHTPADDING', (0, 0), (-1, -1), 2.5 * mm),
            ('GRID', (0, 0), (-1, -1), 0.4, COLOR_BORDER),
            ('LINEBELOW', (0, 0), (-1, 0), 1.5, COLOR_PRIMARY),
        ]

        for ri in range(1, len(data)):
            if ri % 2 == 0:
                style_cmds.append(
                    ('BACKGROUND', (0, ri), (-1, ri), COLOR_TABLE_ALT))

        table.setStyle(TableStyle(style_cmds))
        return table

    def _load_image(self, src, max_width=None, max_height=None):
        """Charge une image et la redimensionne si nécessaire."""
        if max_width is None:
            max_width = PAGE_W - MARGIN_LEFT - MARGIN_RIGHT - 8 * mm
        if max_height is None:
            max_height = 110 * mm

        if not os.path.exists(src):
            return None

        try:
            img = Image(src)
            aspect = img.imageWidth / img.imageHeight

            if img.imageWidth > max_width:
                img.drawWidth = max_width
                img.drawHeight = max_width / aspect

            if img.drawHeight > max_height:
                img.drawHeight = max_height
                img.drawWidth = max_height * aspect

            return img
        except Exception:
            return None

    def _make_code_block(self, code_text, lang=''):
        """Crée un bloc de code formaté."""
        lines = code_text.split('\n')
        wrapped_lines = []
        max_chars = 90
        for line in lines:
            if len(line) > max_chars:
                for j in range(0, len(line), max_chars):
                    wrapped_lines.append(line[j:j + max_chars])
            else:
                wrapped_lines.append(line)

        display_lines = wrapped_lines[:60]
        if len(wrapped_lines) > 60:
            display_lines.append('... (tronqué)')

        display_text = '\n'.join(display_lines)
        display_text = display_text.replace('&', '&amp;')
        display_text = display_text.replace('<', '&lt;')
        display_text = display_text.replace('>', '&gt;')

        para = Paragraph(
            '<font face="Courier" size="6.5">'
            + display_text.replace(chr(10), "<br/>") + '</font>',
            self.styles['CodeFR']
        )
        return para

    def _build_cover_page(self, elements, doc_info):
        """Construit la page de couverture avec l'image pleine page."""
        # The cover image will be drawn directly on canvas in _cover_canvas_draw.
        # We just need a page break here.
        elements.append(PageBreak())

    def _cover_canvas_draw(self, canvas, doc):
        """Dessine la page de couverture image directement sur le canvas."""
        cover_img_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            'assets', 'page_garde.png')

        if not os.path.exists(cover_img_path):
            alt = os.path.join(
                os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                'gabarit_pdf', 'assets', 'page_garde.png')
            if os.path.exists(alt):
                cover_img_path = alt

        if os.path.exists(cover_img_path):
            canvas.drawImage(cover_img_path, 0, 0,
                             width=PAGE_W, height=PAGE_H,
                             preserveAspectRatio=True,
                             anchor='c')
        else:
            # Fallback: simple text cover
            canvas.saveState()
            canvas.setFillColor(COLOR_PRIMARY)
            canvas.rect(0, 0, PAGE_W, PAGE_H, fill=1)
            canvas.setFillColor(white)
            canvas.setFont(FONT_BOLD, 32)
            canvas.drawCentredString(PAGE_W/2, PAGE_H*0.6, 'HYDROPILOT')
            canvas.setFont(FONT_REGULAR, 14)
            canvas.drawCentredString(PAGE_W/2, PAGE_H*0.55,
                                     "Guide d'exploitation utilisateur — De A à Z")
            canvas.setFont(FONT_ITALIC, 10)
            canvas.drawCentredString(PAGE_W/2, PAGE_H*0.1,
                                     'Version 2.0 — Mars 2026')
            canvas.restoreState()

    def _build_cover_fallback(self, elements, doc_info):
        """Page de couverture texte (fallback si pas d'image)."""
        elements.append(Spacer(1, 25 * mm))

        if self.logo_path and os.path.exists(self.logo_path):
            logo = self._load_image(self.logo_path,
                                    max_width=70 * mm, max_height=35 * mm)
            if logo:
                logo.hAlign = 'CENTER'
                elements.append(logo)
                elements.append(Spacer(1, 8 * mm))

        elements.append(HRFlowable(
            width='55%', thickness=2, color=COLOR_PRIMARY,
            spaceBefore=5 * mm, spaceAfter=5 * mm, hAlign='CENTER'
        ))

        title_text = self._clean_inline(self.title)
        elements.append(Paragraph(title_text, self.styles['CoverTitle']))

        if doc_info.get('subtitle'):
            elements.append(Paragraph(
                self._clean_inline(doc_info['subtitle']),
                self.styles['CoverSubtitle']
            ))

        elements.append(Spacer(1, 12 * mm))

        info_items = []
        if doc_info.get('author'):
            info_items.append(f"<b>Auteur :</b> {doc_info['author']}")
        if doc_info.get('version'):
            info_items.append(f"<b>Version :</b> {doc_info['version']}")
        if doc_info.get('date'):
            info_items.append(f"<b>Date :</b> {doc_info['date']}")
        if doc_info.get('scope'):
            info_items.append(f"<b>Périmètre :</b> {doc_info['scope']}")

        for item in info_items:
            elements.append(Paragraph(item, ParagraphStyle(
                'CoverInfo',
                fontName=FONT_REGULAR,
                fontSize=11,
                leading=16,
                textColor=COLOR_TEXT,
                alignment=TA_CENTER,
                spaceAfter=3 * mm,
            )))

        elements.append(Spacer(1, 20 * mm))

        elements.append(HRFlowable(
            width='55%', thickness=1, color=COLOR_BORDER,
            spaceBefore=5 * mm, spaceAfter=5 * mm, hAlign='CENTER'
        ))

        elements.append(Paragraph(
            '<i>Document généré automatiquement — HydroPilot</i>',
            ParagraphStyle(
                'CoverFooter',
                fontName=FONT_ITALIC,
                fontSize=9,
                leading=12,
                textColor=HexColor('#999999'),
                alignment=TA_CENTER,
            )
        ))

    def _build_toc_page(self, elements, doc):
        """Construit la table des matières."""
        elements.append(Paragraph('Table des matières',
                                  self.styles['Heading1FR']))
        elements.append(Spacer(1, 5 * mm))

        for entry in self.toc_entries:
            level = entry['level']
            text = entry['text']
            indent = (level - 1) * 7 * mm

            font = FONT_BOLD if level <= 2 else FONT_REGULAR
            size = 11 if level == 1 else (10 if level == 2 else 9)

            style = ParagraphStyle(
                f'TOC_Level{level}',
                fontName=font,
                fontSize=size,
                leading=14 if level <= 2 else 12,
                textColor=COLOR_PRIMARY if level == 1
                else (COLOR_SECONDARY if level == 2 else COLOR_TEXT),
                leftIndent=indent,
                spaceBefore=2 * mm if level == 1 else 1 * mm,
                spaceAfter=1 * mm,
            )

            bullet = '■' if level == 1 else ('▪' if level == 2 else '·')
            elements.append(Paragraph(
                f'{bullet} {self._clean_inline(text)}', style))

        elements.append(PageBreak())

    def _parse_doc_info(self, md_text):
        """Extrait les métadonnées du document Markdown."""
        info = {}

        title_match = re.search(r'^#\s+(.+)', md_text, re.MULTILINE)
        if title_match:
            info['main_title'] = title_match.group(1).strip()

        sub_match = re.search(r'^##\s+(.+)', md_text, re.MULTILINE)
        if sub_match:
            info['subtitle'] = sub_match.group(1).strip()

        author_match = re.search(r'\*\*Auteur.*?\*\*\s*\n(.+)', md_text)
        if author_match:
            info['author'] = author_match.group(1).strip()

        version_match = re.search(r'\*\*Version.*?\*\*\s*\n(.+)', md_text)
        if version_match:
            info['version'] = version_match.group(1).strip()

        date_match = re.search(r'\*\*Date.*?\*\*\s*\n(.+)', md_text)
        if date_match:
            info['date'] = date_match.group(1).strip()

        scope_match = re.search(r'\*\*Périmètre\*\*\s*\n(.+)', md_text)
        if scope_match:
            info['scope'] = scope_match.group(1).strip()

        return info

    def generate(self, md_path, base_dir=None):
        """Génère le PDF à partir du fichier Markdown."""
        if base_dir is None:
            base_dir = os.path.dirname(os.path.abspath(md_path))

        with open(md_path, 'r', encoding='utf-8') as f:
            md_text = f.read()

        md_text = fix_titles_in_markdown(md_text)

        doc_info = self._parse_doc_info(md_text)
        if not self.title:
            self.title = doc_info.get('main_title', 'Document')

        doc_struct = MarkdownDocument()
        doc_struct.parse(md_text, base_dir)

        story = []

        # Page de couverture
        self._build_cover_page(story, doc_info)

        # Collecter les titres pour la TOC
        for elem in doc_struct.elements:
            if elem['type'] == 'heading':
                self.toc_entries.append({
                    'level': elem['level'],
                    'text': elem['text']
                })

        # Table des matières
        self._build_toc_page(story, doc_struct)

        # Corps du document
        for elem in doc_struct.elements:
            etype = elem['type']

            if etype == 'heading':
                level = elem['level']
                text = self._clean_inline(elem['text'])

                if level == 1:
                    style = self.styles['Heading1FR']
                    self.current_section = elem['text']
                    story.append(HRFlowable(
                        width='100%', thickness=1.5, color=COLOR_PRIMARY,
                        spaceBefore=8 * mm, spaceAfter=0
                    ))
                elif level == 2:
                    style = self.styles['Heading2FR']
                    self.current_subsection = elem['text']
                elif level == 3:
                    style = self.styles['Heading3FR']
                elif level == 4:
                    style = self.styles['Heading4FR']
                else:
                    style = self.styles['Heading5FR']

                story.append(Paragraph(text, style))

            elif etype == 'paragraph':
                if elem.get('_consumed'):
                    continue
                content = self._clean_inline(elem['content'])
                story.append(Paragraph(content, self.styles['BodyFR']))

            elif etype == 'list':
                for item in elem['items']:
                    content = self._clean_inline(item)
                    story.append(Paragraph(
                        f'<bullet>&bull;</bullet> {content}',
                        self.styles['ListItemFR']
                    ))
                story.append(Spacer(1, 2 * mm))

            elif etype == 'numbered_list':
                for idx, item in enumerate(elem['items'], 1):
                    content = self._clean_inline(item)
                    story.append(Paragraph(
                        f'<bullet>{idx}.</bullet> {content}',
                        self.styles['ListItemFR']
                    ))
                story.append(Spacer(1, 2 * mm))

            elif etype == 'blockquote':
                content = self._clean_inline(elem['content'])
                quote_table = Table(
                    [[Paragraph(content, self.styles['QuoteFR'])]],
                    colWidths=[PAGE_W - MARGIN_LEFT - MARGIN_RIGHT - 12 * mm]
                )
                quote_table.setStyle(TableStyle([
                    ('LEFTPADDING', (0, 0), (-1, -1), 5 * mm),
                    ('RIGHTPADDING', (0, 0), (-1, -1), 5 * mm),
                    ('TOPPADDING', (0, 0), (-1, -1), 3 * mm),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 3 * mm),
                    ('LINEBEFORE', (0, 0), (0, 0), 3, COLOR_SECONDARY),
                    ('BACKGROUND', (0, 0), (-1, -1), COLOR_LIGHT_BG),
                ]))
                story.append(quote_table)
                story.append(Spacer(1, 2 * mm))

            elif etype == 'code':
                code_block = self._make_code_block(
                    elem['content'], elem.get('lang', ''))
                story.append(code_block)

            elif etype == 'table':
                table = self._make_table(elem['rows'])
                if table:
                    story.append(table)
                    story.append(Spacer(1, 2 * mm))

            elif etype == 'image':
                src = elem['src']
                alt = elem.get('alt', '')

                img_path = src
                if not os.path.isabs(img_path):
                    img_path = os.path.join(base_dir, src)

                img = self._load_image(img_path)
                if img:
                    img.hAlign = 'CENTER'
                    story.append(Spacer(1, 2 * mm))
                    story.append(img)

                    # Check if next element is a schema caption
                    next_idx = doc_struct.elements.index(elem) + 1
                    if (next_idx < len(doc_struct.elements)
                            and doc_struct.elements[next_idx]['type'] == 'paragraph'
                            and doc_struct.elements[next_idx]['content'].strip().startswith('**Schéma')):
                        caption_text = self._clean_inline(
                            doc_struct.elements[next_idx]['content'])
                        story.append(Spacer(1, 1.5 * mm))
                        story.append(Paragraph(
                            caption_text,
                            ParagraphStyle(
                                'SchemaCaption',
                                fontName=FONT_BOLD,
                                fontSize=10,
                                leading=14,
                                textColor=COLOR_PRIMARY,
                                alignment=TA_CENTER,
                                spaceBefore=1 * mm,
                                spaceAfter=5 * mm,
                            )
                        ))
                        # Mark next element as consumed
                        doc_struct.elements[next_idx]['_consumed'] = True
                    elif alt:
                        story.append(Paragraph(
                            f'<i>Figure : {alt}</i>',
                            self.styles['CaptionFR']
                        ))
                else:
                    story.append(Paragraph(
                        f'<i>[Image non disponible : {alt}]</i>',
                        self.styles['CaptionFR']
                    ))

            elif etype == 'hr':
                story.append(HRFlowable(
                    width='100%', thickness=0.5, color=COLOR_BORDER,
                    spaceBefore=3 * mm, spaceAfter=3 * mm
                ))

        # Générer le document
        doc = SimpleDocTemplate(
            self.output_path,
            pagesize=A4,
            leftMargin=MARGIN_LEFT,
            rightMargin=MARGIN_RIGHT,
            topMargin=MARGIN_TOP,
            bottomMargin=MARGIN_BOTTOM,
            title=self.title,
            author=self.author,
            subject='Guide HydroPilot',
        )

        doc.build(story,
                  onFirstPage=self._cover_canvas_draw,
                  onLaterPages=self._header_footer)
        return self.output_path

    def _header_footer(self, canvas, doc):
        """Dessine les en-têtes et pieds de page. Ignoré sur la couverture."""
        canvas.saveState()

        page_num = canvas.getPageNumber()

        # Page 1 = couverture image pleine page → rien
        if page_num == 1:
            canvas.restoreState()
            return

        if page_num > 2:
            canvas.setFont(FONT_ITALIC, 7)
            canvas.setFillColor(HexColor('#999999'))

            header_text = (self.current_section
                           if self.current_section else self.title)
            if len(header_text) > 65:
                header_text = header_text[:62] + '...'
            canvas.drawString(MARGIN_LEFT, PAGE_H - 14 * mm, header_text)

            canvas.setStrokeColor(COLOR_BORDER)
            canvas.setLineWidth(0.4)
            canvas.line(MARGIN_LEFT, PAGE_H - 16 * mm,
                        PAGE_W - MARGIN_RIGHT, PAGE_H - 16 * mm)

        canvas.setFont(FONT_REGULAR, 8)
        canvas.setFillColor(HexColor('#888888'))
        canvas.drawCentredString(PAGE_W / 2, 11 * mm, f'— {page_num} —')

        canvas.setStrokeColor(COLOR_BORDER)
        canvas.setLineWidth(0.4)
        canvas.line(MARGIN_LEFT, 16 * mm,
                    PAGE_W - MARGIN_RIGHT, 16 * mm)

        canvas.setFont(FONT_ITALIC, 6.5)
        canvas.drawString(MARGIN_LEFT, 11 * mm,
                          "HydroPilot — Guide d'exploitation")
        canvas.drawRightString(PAGE_W - MARGIN_RIGHT, 11 * mm,
                               'Version 2.0 — Mars 2026')

        canvas.restoreState()


# ============================================================
# POINT D'ENTRÉE
# ============================================================

def main():
    parser = argparse.ArgumentParser(
        description="Génère un PDF professionnel à partir d'un fichier "
                    "Markdown avec conventions typographiques françaises."
    )
    parser.add_argument('input', help="Fichier Markdown d'entrée")
    parser.add_argument('output', nargs='?',
                        help='Fichier PDF de sortie '
                             '(défaut : même nom avec .pdf)')
    parser.add_argument('--logo',
                        help='Chemin vers le logo pour la page de couverture')
    parser.add_argument('--title', help='Titre principal '
                        '(remplace celui du Markdown)')
    parser.add_argument('--author', default='', help='Auteur du document')

    args = parser.parse_args()

    if not os.path.exists(args.input):
        print(f"Erreur : le fichier '{args.input}' n'existe pas.")
        sys.exit(1)

    output = args.output
    if not output:
        output = os.path.splitext(args.input)[0] + '.pdf'

    print(f"Génération du PDF à partir de : {args.input}")
    print(f"Sortie : {output}")

    generator = PDFTemplate(
        output_path=output,
        title=args.title or '',
        author=args.author,
        logo_path=args.logo,
    )

    result = generator.generate(args.input)
    print(f"PDF généré avec succès : {result}")


if __name__ == '__main__':
    main()
