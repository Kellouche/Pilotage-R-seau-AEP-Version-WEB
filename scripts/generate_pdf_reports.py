#!/usr/bin/env python3
"""
Générateur de rapports PDF pour HydroPilot
- Amélioration des graphiques (format A4, lisibilité, lissage)
- Génération de PDF avec sommaire, pagination
- Intégration des graphiques et fichiers CSV
"""

from __future__ import annotations

import csv
import math
import os
import warnings
from datetime import datetime
from pathlib import Path
from typing import Any

# Configuration matplotlib pour environnement web (backend non-GUI)
import matplotlib
matplotlib.use('Agg')

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.lines as mlines
import numpy as np
import pandas as pd
from matplotlib.ticker import MaxNLocator

# Configuration A4 (dimensions en pouces pour matplotlib)
A4_WIDTH_IN = 11.69
A4_HEIGHT_IN = 8.27
A4_LANDSCAPE = (A4_WIDTH_IN, A4_HEIGHT_IN)
A4_PORTRAIT = (A4_HEIGHT_IN, A4_WIDTH_IN)

# DPI pour qualité impression
PRINT_DPI = 300
SCREEN_DPI = 150

# Palette de couleurs professionnelle
COLORS = {
    "primary": "#1e40af",      # Bleu foncé
    "secondary": "#7c3aed",    # Violet
    "accent1": "#059669",      # Vert
    "accent2": "#dc2626",      # Rouge
    "accent3": "#d97706",      # Orange
    "accent4": "#0f766e",      # Teal
    "accent5": "#be185d",      # Rose
    "grid": "#e5e7eb",
    "text": "#1f2937",
    "text_light": "#6b7280",
    "background": "#ffffff",
}

# Couleurs pour les courbes multiples
CURVE_COLORS = [
    "#1e40af", "#059669", "#7c3aed", "#dc2626", "#d97706",
    "#0f766e", "#be185d", "#4b5563", "#0891b2", "#65a30d",
    "#9333ea", "#ca8a04", "#16a34a", "#db2777", "#0ea5e9",
]


def get_branding_info():
    """Récupère les informations de branding du projet."""
    branding_path = Path(__file__).parent.parent / "core" / "branding.py"
    program_name = "HydroPilot Multi-Agents AEP"
    author_name = "Dr Kellouche Abdelhakim"
    
    if branding_path.exists():
        try:
            with open(branding_path, "r", encoding="utf-8") as f:
                content = f.read()
                for line in content.splitlines():
                    if line.startswith("PROGRAM_NAME"):
                        program_name = line.split("=")[1].strip().strip('"').strip("'")
                    elif line.startswith("AUTHOR_NAME"):
                        author_name = line.split("=")[1].strip().strip('"').strip("'")
        except Exception:
            pass
    
    return program_name, author_name


PROGRAM_NAME, AUTHOR_NAME = get_branding_info()


def add_branding_header(fig, ax=None, fontsize=9, color="#6b7280"):
    """
    Ajoute le branding en bas-gauche, de manière uniforme avec les autres figures du projet.
    """
    signature = f"{PROGRAM_NAME} | {AUTHOR_NAME}"
    fig.text(0.012, 0.012, signature, ha='left', va='bottom', fontsize=fontsize, color=color, fontweight='normal')


def _smooth_curve(y: list, window: int = 5) -> list:
    """Lisse une courbe avec une moyenne mobile."""
    if len(y) < window:
        return y
    y_arr = np.array(y)
    # Padding pour maintenir la longueur
    padded = np.pad(y_arr, (window // 2, window // 2), mode='edge')
    kernel = np.ones(window) / window
    smoothed = np.convolve(padded, kernel, mode='valid')
    return smoothed.tolist()


def _downsample_data(x: list, y: list, max_points: int = 100) -> tuple:
    """Sous-échantillonne les données pour la lisibilité."""
    if len(x) <= max_points:
        return x, y
    indices = np.linspace(0, len(x) - 1, max_points, dtype=int)
    return [x[i] for i in indices], [y[i] for i in indices]


def improve_pressure_drop_profile(
    csv_path: Path,
    output_path: Path,
    title: str = None,
    smooth: bool = True,
    show_legend: bool = True,
    targets_filter: list = None
) -> bool:
    """
    Améliore le graphique de profil de chute de pression.
    Format A4 optimisé pour écran et impression.
    """
    if not csv_path.exists():
        return False
    
    try:
        df = pd.read_csv(csv_path, comment='#')
    except Exception:
        return False
    
    if df.empty:
        return False
    
    # Vérifier que les colonnes nécessaires existent
    required_cols = ['distance_km', 'chute_pression_m']
    if not all(col in df.columns for col in required_cols):
        print(f"  Colonnes manquantes dans {csv_path.name}: {required_cols}")
        return False
    
    # Vérifier qu'il y a une colonne 'cible' pour grouper
    if 'cible' not in df.columns:
        print(f"  Colonne 'cible' manquante dans {csv_path.name}")
        return False
    
    # Filtrer les cibles si spécifié
    if targets_filter:
        df = df[df['cible'].isin(targets_filter)]
    
    if df.empty:
        return False
        
    # Grouper par cible (branche terminale)
    grouped = df.groupby('cible')
    
    # Calculer le nombre de sous-graphiques nécessaires
    n_profiles = len(grouped)
    if n_profiles == 0:
        return False
    
    # Forcer sur une seule page pour les profils critiques
    n_pages = 1
    max_per_page = n_profiles
    
    all_output_files = []
    
    for page_idx in range(n_pages):
        start_idx = page_idx * max_per_page
        end_idx = min(start_idx + max_per_page, n_profiles)
        page_targets = list(grouped.groups.keys())[start_idx:end_idx]
        n_page_profiles = len(page_targets)
        
        # Créer la figure avec dimensions A4
        fig_height = max(4.0, 2.2 * n_page_profiles + 1.5)
        fig, axes = plt.subplots(n_page_profiles, 1, figsize=(A4_WIDTH_IN, fig_height))
        
        if n_page_profiles == 1:
            axes = [axes]
        
        # Trouver l'échelle Y globale pour uniformité
        global_ymax = 0
        for target in page_targets:
            group_data = grouped.get_group(target)
            if 'chute_pression_m' in group_data.columns:
                max_drop = group_data['chute_pression_m'].max()
                global_ymax = max(global_ymax, max_drop)
        global_ymax = max(1.0, global_ymax * 1.1)
        
        for ax_idx, target in enumerate(page_targets):
            ax = axes[ax_idx]
            group_data = grouped.get_group(target).sort_values('distance_km')
            
            x = group_data['distance_km'].values
            y = group_data['chute_pression_m'].values
            
            # Sous-échantillonnage si nécessaire
            if len(x) > 80:
                x, y = _downsample_data(list(x), list(y), 80)
            
            # Lissage optionnel
            if smooth and len(y) > 5:
                y_smooth = _smooth_curve(list(y), window=5)
            else:
                y_smooth = y
            
            # Tracer la courbe principale
            color = CURVE_COLORS[ax_idx % len(CURVE_COLORS)]
            ax.plot(x, y_smooth, color=color, linewidth=2.0, alpha=0.9, 
                   label=f"Branche {target}")
            
            # Points de données
            ax.scatter(x, y, color=color, s=30, alpha=0.6, edgecolors='white', 
                      linewidth=0.5, zorder=5)
            
            # Marquer les segments critiques (pente élevée) avec annotations
            if len(x) > 1:
                slopes = []
                mid_x = []
                segment_labels = []
                for i in range(1, len(x)):
                    dx = max(1e-6, x[i] - x[i-1])
                    dy = y[i] - y[i-1]
                    slope = dy / (dx * 10)  # m/100m
                    slopes.append(slope)
                    mid_x.append((x[i] + x[i-1]) / 2)
                    # Récupérer le noeud pour le label du segment
                    if 'noeud' in group_data.columns:
                        node_name = group_data.iloc[i]['noeud'] if i < len(group_data) else f"S{i}"
                        segment_labels.append(f"→{node_name}")
                    else:
                        segment_labels.append(f"S{i}")
                
                if slopes:
                    q90 = np.percentile(slopes, 90) if len(slopes) > 3 else max(slopes)
                    critical_count = 0
                    for i, slope in enumerate(slopes):
                        if slope >= q90 and slope > 0.1:
                            ax.scatter([mid_x[i]], [(y[i] + y[i+1])/2], 
                                      color=COLORS['accent2'], s=60, marker='v',
                                      edgecolors='white', linewidth=1, zorder=6,
                                      label='Segment critique' if critical_count == 0 else '')
                            # Ajouter annotation du segment critique
                            ax.annotate(segment_labels[i], 
                                       xy=(mid_x[i], (y[i] + y[i+1])/2),
                                       xytext=(0, 10), textcoords='offset points',
                                       fontsize=7, color=COLORS['accent2'],
                                       fontweight='bold', ha='center',
                                       bbox=dict(boxstyle='round,pad=0.3', 
                                                facecolor='white', alpha=0.8))
                            critical_count += 1
            
            # Configuration des axes
            ax.set_xlim(0, max(x) * 1.05 if max(x) > 0 else 1)
            ax.set_ylim(0, global_ymax)
            ax.set_ylabel('ΔP (m)', fontsize=10, fontweight='medium')
            ax.grid(True, linestyle='--', alpha=0.3, color=COLORS['grid'])
            
            # Source info avec indication du segment terminal
            source = group_data['source'].iloc[0] if 'source' in group_data.columns else 'N/A'
            segment_info = f" (Segment: {target})" if target else ""
            ax.set_title(f"Zone {source} → {target}{segment_info}", fontsize=10, fontweight='bold',
                        loc='left', color=COLORS['text'], pad=8)
            
            # Style des ticks
            ax.tick_params(axis='both', labelsize=9)
            ax.yaxis.set_major_locator(MaxNLocator(integer=True, nbins=6))
        
        # Axe X commun sur le dernier subplot
        axes[-1].set_xlabel('Distance cumulée le long du profil (km)', fontsize=10, fontweight='medium')
        
        # Titre global
        base_title = title or "Profils de chute de pression"
        if n_pages > 1:
            base_title += f" (page {page_idx + 1}/{n_pages})"
        fig.suptitle(base_title, fontsize=13, fontweight='bold', color=COLORS['text'], y=0.98)
        
        # Branding standardisé en haut
        add_branding_header(fig)
        
        # Légende globale avec symboles expliqués (horizontale, en haut à gauche)
        if show_legend:
            legend_handles = []
            
            # Ajouter le symbole triangle inversé pour les segments critiques
            legend_handles.append(plt.Line2D([0], [0], marker='v', color='w', markerfacecolor=COLORS['accent2'], 
                                              markersize=10, label='▼ Segment critique (pente élevée)'))
            # Ajouter le symbole rond pour les points de données
            legend_handles.append(plt.Line2D([0], [0], marker='o', color='w', markerfacecolor=COLORS['primary'], 
                                              markersize=8, label='● Point de données'))
            
            fig.legend(handles=legend_handles, loc='upper left', fontsize=9, 
                      framealpha=0.95, ncol=2, bbox_to_anchor=(0.02, 0.98))
        
        # Ajustement du layout
        plt.tight_layout(rect=[0.02, 0.03, 0.98, 0.95])
        
        # Sauvegarde
        if n_pages == 1:
            output_file = output_path
        else:
            output_file = output_path.parent / f"{output_path.stem}_page{page_idx+1}{output_path.suffix}"
        
        fig.savefig(output_file, dpi=PRINT_DPI, bbox_inches='tight', 
                   facecolor='white', edgecolor='none')
        plt.close(fig)
        all_output_files.append(output_file)
    
    return True


def improve_comparison_plot(
    csv_path: Path,
    output_path: Path,
    title: str,
    y_label: str,
    y_limits: tuple = None,
    thresholds: list = None
) -> bool:
    """
    Améliore les graphiques comparatifs (pressions ou vitesses).
    """
    if not csv_path.exists():
        return False
    
    try:
        df = pd.read_csv(csv_path, comment='#')
    except Exception:
        return False
    
    if df.empty:
        return False
    
    fig, ax = plt.subplots(figsize=A4_LANDSCAPE)
    
    # Trouver les colonnes de séries temporelles
    time_col = None
    for col in ['heure', 'heure_h', 'time', 'hours']:
        if col in df.columns:
            time_col = col
            break
    
    if time_col is None:
        return False
    
    # Identifier les colonnes de données (exclure les métadonnées)
    meta_cols = ['source', 'cible', 'noeud', 'distance_km', 'pression_m', 'chute_pression_m', time_col]
    data_cols = [c for c in df.columns if c not in meta_cols and df[c].dtype in ['float64', 'int64']]
    
    # Si pas de colonnes de données, utiliser les données par nœud
    if not data_cols and 'noeud' in df.columns:
        # Grouper par nœud et tracer
        grouped = df.groupby('noeud')
        for idx, (node, group) in enumerate(grouped):
            if idx >= 12:  # Limiter à 12 courbes
                break
            color = CURVE_COLORS[idx % len(CURVE_COLORS)]
            group_sorted = group.sort_values(time_col)
            x = group_sorted[time_col].values
            y = group_sorted.get('pression_m', group_sorted.get('vitesse', group_sorted.get('vitesse_m_s', []))).values
            if len(y) > 0:
                ax.plot(x, y, color=color, linewidth=1.5, alpha=0.85, label=node)
    else:
        # Tracer chaque colonne de données
        x = df[time_col].values
        for idx, col in enumerate(data_cols[:12]):
            color = CURVE_COLORS[idx % len(CURVE_COLORS)]
            y = df[col].values
            ax.plot(x, y, color=color, linewidth=1.5, alpha=0.85, label=col)
    
    # Seuils
    if thresholds:
        for thresh in thresholds:
            ax.axhline(thresh['value'], color=thresh['color'], linestyle='--', 
                      linewidth=1.2, alpha=0.8, label=thresh['label'])
    
    # Configuration
    ax.set_xlabel('Temps (h)', fontsize=11, fontweight='medium')
    ax.set_ylabel(y_label, fontsize=11, fontweight='medium')
    ax.set_title(title, fontsize=13, fontweight='bold', color=COLORS['text'], pad=12)
    ax.grid(True, linestyle='--', alpha=0.3, color=COLORS['grid'])
    
    if y_limits:
        ax.set_ylim(y_limits)
    
    # Légende
    ax.legend(loc='upper right', fontsize=9, framealpha=0.95, ncol=2)
    
    # Branding standardisé en haut
    add_branding_header(fig)
    
    plt.tight_layout()
    fig.savefig(output_path, dpi=PRINT_DPI, bbox_inches='tight', 
               facecolor='white', edgecolor='none')
    plt.close(fig)
    
    return True


def improve_heatmap(
    csv_path: Path,
    output_path: Path,
    seuil_min: float = 20.0,
    seuil_max: float = 70.0,
    title: str = "Heatmap de non-conformité de pression"
) -> bool:
    """
    Améliore le heatmap de non-conformité.
    """
    if not csv_path.exists():
        return False
    
    try:
        df = pd.read_csv(csv_path, comment='#')
    except Exception:
        return False
    
    if df.empty or 'noeud' not in df.columns:
        return False
    
    # Identifier les colonnes de pression par heure
    time_cols = [c for c in df.columns if c not in ['noeud', 'conduite_ref', 'source', 'cible'] 
                 and df[c].dtype in ['float64', 'int64']]
    
    if not time_cols:
        return False
    
    # Créer la matrice
    nodes = df['noeud'].values[:20]  # Top 20 nœuds
    matrix = df[time_cols].values[:20]
    
    # Calculer les écarts aux seuils
    matrix_deviations = np.where(matrix < seuil_min, matrix - seuil_min,
                                 np.where(matrix > seuil_max, matrix - seuil_max, 0))
    
    fig, ax = plt.subplots(figsize=A4_LANDSCAPE)
    
    vmax = max(1.0, np.abs(matrix_deviations).max())
    im = ax.imshow(matrix_deviations, aspect='auto', cmap='RdBu_r', 
                   vmin=-vmax, vmax=vmax)
    
    cbar = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02)
    cbar.set_label('Écart aux seuils (m)', fontsize=10)
    
    ax.set_yticks(range(len(nodes)))
    ax.set_yticklabels(nodes, fontsize=8)
    ax.set_xlabel('Temps (h)', fontsize=11, fontweight='medium')
    ax.set_ylabel('Nœuds prioritaires', fontsize=11, fontweight='medium')
    ax.set_title(title, fontsize=13, fontweight='bold', color=COLORS['text'], pad=12)
    
    # Branding standardisé en haut
    add_branding_header(fig)
    
    plt.tight_layout()
    fig.savefig(output_path, dpi=PRINT_DPI, bbox_inches='tight', 
               facecolor='white', edgecolor='none')
    plt.close(fig)
    
    return True


def improve_map_plot(
    input_png: Path,
    output_png: Path,
    title: str = None
) -> bool:
    """
    Améliore une carte de réseau existante en la redimensionnant en A4.
    """
    if not input_png.exists():
        return False
    
    try:
        from PIL import Image
    except ImportError:
        # Si PIL n'est pas disponible, copier simplement le fichier
        import shutil
        shutil.copy(input_png, output_png)
        return True
    
    try:
        img = Image.open(input_png)
        
        # Redimensionner pour A4 avec résolution d'impression
        target_width = int(A4_WIDTH_IN * PRINT_DPI)
        target_height = int(A4_HEIGHT_IN * PRINT_DPI)
        
        # Calculer le ratio pour maintenir les proportions
        img_ratio = img.width / img.height
        target_ratio = target_width / target_height
        
        if img_ratio > target_ratio:
            # Image plus large, ajuster la largeur
            new_width = target_width
            new_height = int(target_width / img_ratio)
        else:
            # Image plus haute, ajuster la hauteur
            new_height = target_height
            new_width = int(target_height * img_ratio)
        
        # Redimensionner avec haute qualité
        img_resized = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
        
        # Créer un canvas A4 blanc
        canvas = Image.new('RGB', (target_width, target_height), 'white')
        
        # Centrer l'image
        x_offset = (target_width - new_width) // 2
        y_offset = (target_height - new_height) // 2
        canvas.paste(img_resized, (x_offset, y_offset))
        
        canvas.save(output_png, 'PNG', dpi=(PRINT_DPI, PRINT_DPI))
        return True
        
    except Exception as e:
        print(f"Erreur lors du redimensionnement: {e}")
        import shutil
        shutil.copy(input_png, output_png)
        return True


# ============================================================================
# Génération PDF
# ============================================================================

def create_pdf_report(
    output_dir: Path,
    pdf_path: Path,
    title: str,
    subtitle: str = None,
    include_csv: bool = True
) -> bool:
    """
    Crée un rapport PDF avec sommaire, pagination, graphiques et CSV.
    Utilise reportlab si disponible, sinon FPDF.
    """
    try:
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.units import inch, cm
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.colors import HexColor
        from reportlab.platypus import (
            SimpleDocTemplate, Paragraph, Spacer, Image, 
            Table, TableStyle, PageBreak, KeepTogether
        )
        from reportlab.lib import colors
        USE_REPORTLAB = True
    except ImportError:
        USE_REPORTLAB = False
    
    if not USE_REPORTLAB:
        # Fallback vers FPDF
        try:
            from fpdf import FPDF
            return _create_pdf_with_fpdf(output_dir, pdf_path, title, subtitle, include_csv)
        except ImportError:
            print("Erreur: reportlab ou fpdf2 requis pour générer les PDFs")
            print("Installez avec: pip install reportlab ou pip install fpdf2")
            return False
    
    # Configuration du document
    page_width, page_height = landscape(A4)
    
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=landscape(A4),
        rightMargin=1*cm,
        leftMargin=1*cm,
        topMargin=1.5*cm,
        bottomMargin=1.5*cm
    )
    
    # Styles
    styles = getSampleStyleSheet()
    
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=18,
        textColor=HexColor('#1e40af'),
        spaceAfter=20,
        alignment=1  # Centré
    )
    
    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading2'],
        fontSize=14,
        textColor=HexColor('#1f2937'),
        spaceBefore=15,
        spaceAfter=10
    )
    
    normal_style = ParagraphStyle(
        'CustomNormal',
        parent=styles['Normal'],
        fontSize=10,
        textColor=HexColor('#374151'),
        spaceAfter=8
    )
    
    # Contenu du document
    story = []
    
    # Page de titre
    story.append(Spacer(1, 2*inch))
    story.append(Paragraph(title, title_style))
    
    if subtitle:
        story.append(Paragraph(subtitle, normal_style))
    
    story.append(Spacer(1, 0.5*inch))
    
    # Informations du rapport
    info_data = [
        ["Programme:", PROGRAM_NAME],
        ["Auteur:", AUTHOR_NAME],
        ["Date de création:", datetime.now().strftime('%Y-%m-%d %H:%M:%S')],
    ]
    
    info_table = Table(info_data, colWidths=[3*cm, 8*cm])
    info_table.setStyle(TableStyle([
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTNAME', (1, 0), (1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('TEXTCOLOR', (0, 0), (-1, -1), HexColor('#374151')),
        ('ALIGN', (0, 0), (0, -1), 'RIGHT'),
        ('ALIGN', (1, 0), (1, -1), 'LEFT'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(info_table)
    
    story.append(PageBreak())
    
    # Sommaire
    story.append(Paragraph("Sommaire", heading_style))
    story.append(Spacer(1, 0.3*inch))
    
    # Lister les fichiers
    png_files = sorted(output_dir.glob("*.png"))
    csv_files = sorted(output_dir.glob("*.csv"))
    txt_files = sorted(output_dir.glob("*.txt"))
    
    toc_items = []
    page_num = 3  # Commence après titre et sommaire
    
    for i, png in enumerate(png_files, 1):
        toc_items.append([str(i), png.stem, f"Page {page_num}"])
        page_num += 1
    
    if include_csv and csv_files:
        toc_items.append(["", "Données CSV", f"Page {page_num}"])
    
    if toc_items:
        toc_table = Table(toc_items, colWidths=[1*cm, 15*cm, 3*cm])
        toc_table.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('TEXTCOLOR', (0, 0), (-1, -1), HexColor('#374151')),
            ('ALIGN', (0, 0), (0, -1), 'CENTER'),
            ('ALIGN', (2, 0), (2, -1), 'RIGHT'),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('LINEBELOW', (0, 0), (-1, -2), 0.5, HexColor('#e5e7eb')),
        ]))
        story.append(toc_table)
    
    story.append(PageBreak())
    
    # Graphiques
    for png in png_files:
        story.append(Paragraph(png.stem.replace('_', ' ').title(), heading_style))
        
        # Calculer les dimensions pour tenir dans la page
        max_width = page_width - 2*cm
        max_height = page_height - 4*cm
        
        try:
            img = Image(str(png), width=max_width, height=max_height)
            img.preserveAspectRatio = True
            story.append(img)
        except Exception as e:
            story.append(Paragraph(f"[Image non disponible: {png.name}]", normal_style))
        
        story.append(Spacer(1, 0.3*inch))
        
        # Ajouter le fichier txt associé si existant
        txt_file = png.with_suffix('.txt')
        if txt_file.exists():
            try:
                with open(txt_file, 'r', encoding='utf-8') as f:
                    txt_content = f.read()[:500]  # Limiter la longueur
                story.append(Paragraph(txt_content.replace('\n', '<br/>'), normal_style))
            except Exception:
                pass
        
        story.append(PageBreak())
    
    # Fichiers CSV
    if include_csv and csv_files:
        story.append(Paragraph("Données tabulaires", heading_style))
        story.append(Spacer(1, 0.2*inch))
        
        for csv_file in csv_files:
            story.append(Paragraph(f"Fichier: {csv_file.name}", normal_style))
            
            try:
                df = pd.read_csv(csv_file, comment='#', nrows=20)  # Limiter à 20 lignes
                
                # Convertir en tableau
                data = [df.columns.tolist()]
                for _, row in df.iterrows():
                    data.append([str(v)[:30] for v in row.values])
                
                col_width = (page_width - 2*cm) / len(df.columns)
                csv_table = Table(data, colWidths=[col_width]*len(df.columns))
                csv_table.setStyle(TableStyle([
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                    ('FONTSIZE', (0, 0), (-1, -1), 8),
                    ('BACKGROUND', (0, 0), (-1, 0), HexColor('#1e40af')),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('GRID', (0, 0), (-1, -1), 0.5, HexColor('#e5e7eb')),
                    ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
                    ('TOPPADDING', (0, 0), (-1, -1), 4),
                ]))
                story.append(csv_table)
                story.append(Spacer(1, 0.3*inch))
                
            except Exception as e:
                story.append(Paragraph(f"[Erreur lecture CSV: {e}]", normal_style))
    
    # Générer le PDF
    try:
        doc.build(story)
        return True
    except Exception as e:
        print(f"Erreur génération PDF: {e}")
        return False


def _create_pdf_with_fpdf(
    output_dir: Path,
    pdf_path: Path,
    title: str,
    subtitle: str = None,
    include_csv: bool = True
) -> bool:
    """
    Version alternative avec FPDF.
    """
    from fpdf import FPDF
    
    class PDF(FPDF):
        def header(self):
            self.set_font('Helvetica', 'B', 10)
            self.set_text_color(30, 64, 175)
            self.cell(0, 10, PROGRAM_NAME, 0, 0, 'L')
            self.cell(0, 10, f"Page {self.page_no()}", 0, 1, 'R')
            self.ln(5)
        
        def footer(self):
            self.set_y(-15)
            self.set_font('Helvetica', 'I', 8)
            self.set_text_color(107, 114, 128)
            self.cell(0, 10, f"{AUTHOR_NAME} | {datetime.now().strftime('%Y-%m-%d')}", 0, 0, 'C')
    
    # PDF en mode paysage A4
    pdf = PDF('L', 'mm', 'A4')
    pdf.set_auto_page_break(auto=True, margin=15)
    
    # Page de titre
    pdf.add_page()
    pdf.set_font('Helvetica', 'B', 24)
    pdf.set_text_color(30, 64, 175)
    pdf.ln(40)
    pdf.cell(0, 15, title, 0, 1, 'C')
    
    if subtitle:
        pdf.set_font('Helvetica', '', 12)
        pdf.set_text_color(55, 65, 81)
        pdf.cell(0, 10, subtitle, 0, 1, 'C')
    
    pdf.ln(20)
    pdf.set_font('Helvetica', '', 11)
    pdf.cell(0, 8, f"Programme: {PROGRAM_NAME}", 0, 1, 'C')
    pdf.cell(0, 8, f"Auteur: {AUTHOR_NAME}", 0, 1, 'C')
    pdf.cell(0, 8, f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", 0, 1, 'C')
    
    # Sommaire
    pdf.add_page()
    pdf.set_font('Helvetica', 'B', 16)
    pdf.set_text_color(31, 41, 55)
    pdf.cell(0, 10, "Sommaire", 0, 1, 'L')
    pdf.ln(5)
    
    png_files = sorted(output_dir.glob("*.png"))
    csv_files = sorted(output_dir.glob("*.csv"))
    
    pdf.set_font('Helvetica', '', 10)
    for i, png in enumerate(png_files, 1):
        pdf.cell(0, 7, f"{i}. {png.stem}", 0, 1, 'L')
    
    if include_csv and csv_files:
        pdf.cell(0, 7, f"Données CSV", 0, 1, 'L')
    
    # Graphiques
    for png in png_files:
        pdf.add_page()
        pdf.set_font('Helvetica', 'B', 12)
        pdf.cell(0, 10, png.stem.replace('_', ' ').title(), 0, 1, 'L')
        
        # Centrer l'image
        page_width = 297 - 20  # A4 paysage moins marges
        page_height = 210 - 40
        
        try:
            # Obtenir les dimensions de l'image
            from PIL import Image as PILImage
            with PILImage.open(png) as img:
                img_width, img_height = img.size
            
            # Calculer le ratio
            ratio = min(page_width / (img_width/10), page_height / (img_height/10))
            w = (img_width/10) * ratio
            h = (img_height/10) * ratio
            
            x = (297 - w) / 2
            pdf.image(str(png), x=x, y=35, w=w)
        except Exception:
            pdf.image(str(png), x=10, y=35, w=page_width)
        
        # Fichier txt associé
        txt_file = png.with_suffix('.txt')
        if txt_file.exists():
            pdf.set_y(180)
            pdf.set_font('Helvetica', '', 8)
            try:
                with open(txt_file, 'r', encoding='utf-8') as f:
                    content = f.read()[:300]
                pdf.multi_cell(0, 4, content)
            except Exception:
                pass
    
    # CSV
    if include_csv and csv_files:
        for csv_file in csv_files:
            pdf.add_page()
            pdf.set_font('Helvetica', 'B', 12)
            pdf.cell(0, 10, f"Données: {csv_file.name}", 0, 1, 'L')
            
            try:
                df = pd.read_csv(csv_file, comment='#', nrows=15)
                
                # En-têtes
                pdf.set_font('Helvetica', 'B', 8)
                col_width = (297 - 20) / len(df.columns)
                for col in df.columns:
                    pdf.cell(col_width, 6, str(col)[:15], 1, 0, 'C')
                pdf.ln()
                
                # Données
                pdf.set_font('Helvetica', '', 7)
                for _, row in df.iterrows():
                    for val in row.values:
                        pdf.cell(col_width, 5, str(val)[:15], 1, 0, 'C')
                    pdf.ln()
                    
            except Exception as e:
                pdf.cell(0, 10, f"Erreur: {e}", 0, 1, 'L')
    
    pdf.output(str(pdf_path))
    return True


def process_project_outputs(project_path: Path, skip_profiles: bool = False) -> dict:
    """
    Traite tous les outputs d'un projet et génère les PDFs.
    """
    project_path = Path(project_path)
    outputs_dir = project_path / "outputs"
    
    if not outputs_dir.exists():
        print(f"Erreur: dossier outputs non trouvé dans {project_path}")
        return {}
    
    results = {
        "cartes": None,
        "courbes_pression_vitesse": None
    }
    
    # Traiter le dossier cartes
    cartes_dir = outputs_dir / "cartes"
    if cartes_dir.exists():
        print(f"\nTraitement du dossier: {cartes_dir}")
        
        # Améliorer les graphiques (exclure les fichiers déjà améliorés)
        for png in cartes_dir.glob("*.png"):
            if "_improved" in png.stem:
                continue  # Ignorer les fichiers déjà améliorés
            improved_png = cartes_dir / f"{png.stem}_improved.png"
            if improve_map_plot(png, improved_png):
                print(f"  Graphique amélioré: {improved_png.name}")
        
        # Générer le PDF
        pdf_path = cartes_dir / f"rapport_cartes_{project_path.name}.pdf"
        if create_pdf_report(
            cartes_dir, pdf_path,
            title=f"Rapport Cartes - {project_path.name}",
            subtitle="Visualisation du réseau et branches critiques",
            include_csv=False
        ):
            results["cartes"] = str(pdf_path)
            print(f"  PDF généré: {pdf_path}")
    
    # Traiter le dossier courbes/pression_vitesse
    pression_vitesse_dir = outputs_dir / "courbes" / "pression_vitesse"
    if pression_vitesse_dir.exists():
        print(f"\nTraitement du dossier: {pression_vitesse_dir}")
        
        # Extraire les branches critiques depuis les fichiers TXT
        critical_targets = []
        cartes_dir = outputs_dir / "cartes"
        import re
        
        def extract_profiles_from_txt(txt_path):
            profiles = []
            if not txt_path.exists():
                return profiles
            content = txt_path.read_text(encoding='utf-8')
            pattern = r'Profil #\d+:\s*(\w+)'
            matches = re.findall(pattern, content)
            return profiles + matches
        
        # Trouver automatiquement les fichiers de branches critiques
        if cartes_dir.exists():
            for txt_file in cartes_dir.glob("branches_critiques_*_source_*.txt"):
                profiles = extract_profiles_from_txt(txt_file)
                critical_targets.extend(profiles)
        
        critical_targets = list(set(critical_targets))  # Dédupliquer
        if critical_targets:
            print(f"  Branches critiques extraites des TXT: {critical_targets}")
        
        # Améliorer les profils de chute de pression (fichiers avec données complètes)
        if skip_profiles:
            print("  [INFO] Profils de chute de pression désactivés (skip_profiles).")
        else:
            for csv_file in pression_vitesse_dir.glob("profils_chute_pression*.csv"):
                # Ignorer les fichiers de résumé qui n'ont pas la structure attendue
                if 'resume' in csv_file.name.lower():
                    continue
                # Vérifier si le fichier PNG amélioré existe déjà
                output_png = pression_vitesse_dir / f"{csv_file.stem}_critique.png"
                if output_png.exists():
                    continue  # Ne pas recréer
                # Utiliser les branches critiques comme filtre si disponibles
                targets_filter = critical_targets if critical_targets else None
                if improve_pressure_drop_profile(csv_file, output_png, targets_filter=targets_filter):
                    print(f"  Profil critique généré: {output_png.name}")
        
        # Générer le PDF
        pdf_path = pression_vitesse_dir / f"rapport_pression_vitesse_{project_path.name}.pdf"
        if create_pdf_report(
            pression_vitesse_dir, pdf_path,
            title=f"Rapport Pression-Vitesse - {project_path.name}",
            subtitle="Analyse des performances hydrauliques",
            include_csv=True
        ):
            results["courbes_pression_vitesse"] = str(pdf_path)
            print(f"  PDF généré: {pdf_path}")
    
    return results


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Générateur de rapports PDF HydroPilot")
    parser.add_argument("project_path", help="Chemin du projet")
    parser.add_argument("--output-dir", "-o", help="Dossier de sortie (défaut: outputs du projet)")
    parser.add_argument(
        "--skip-profiles",
        action="store_true",
        help="Ignorer l'amélioration des profils de chute de pression.",
    )
    args = parser.parse_args()
    
    project = Path(args.project_path)
    if not project.exists():
        print(f"Erreur: projet non trouvé: {project}")
        exit(1)
    
    results = process_project_outputs(project, skip_profiles=args.skip_profiles)
    
    print("\n" + "="*60)
    print("RÉSUMÉ")
    print("="*60)
    for key, value in results.items():
        if value:
            print(f"  {key}: {value}")
        else:
            print(f"  {key}: non généré")
