"""
Fonctions orphelines déplacées depuis scripts/generate_pdf_reports.py

Raison: Améliorent la qualité des graphiques comparatifs et heatmaps
mais n'ont jamais été intégrées au pipeline process_project_outputs.
Audit: 2026-03-29
"""
from pathlib import Path


def improve_comparison_plot(csv_path: Path, output_path: Path, title: str, y_label: str,
                            y_limits: tuple = None, thresholds: list = None) -> bool:
    """Améliore les graphiques comparatifs (pressions ou vitesses)."""
    import pandas as pd
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np

    PRINT_DPI = 300
    A4_LANDSCAPE = (11.69, 8.27)
    CURVE_COLORS = ['#2563eb', '#dc2626', '#16a34a', '#9333ea', '#ea580c',
                    '#0891b2', '#c026d3', '#65a30d', '#e11d48', '#0d9488',
                    '#7c3aed', '#ca8a04']
    COLORS = {'text': '#1e293b', 'grid': '#e2e8f0', 'bg': '#ffffff'}

    if not csv_path.exists():
        return False

    try:
        df = pd.read_csv(csv_path, comment='#')
    except Exception:
        return False

    if df.empty:
        return False

    fig, ax = plt.subplots(figsize=A4_LANDSCAPE)

    time_col = None
    for col in ['heure', 'heure_h', 'time', 'hours']:
        if col in df.columns:
            time_col = col
            break

    if time_col is None:
        return False

    meta_cols = ['source', 'cible', 'noeud', 'distance_km', 'pression_m', 'chute_pression_m', time_col]
    data_cols = [c for c in df.columns if c not in meta_cols and df[c].dtype in ['float64', 'int64']]

    if not data_cols and 'noeud' in df.columns:
        grouped = df.groupby('noeud')
        for idx, (node, group) in enumerate(grouped):
            if idx >= 12:
                break
            color = CURVE_COLORS[idx % len(CURVE_COLORS)]
            ax.plot(group[time_col], group['pression_m'] if 'pression_m' in group.columns else group.iloc[:, -1],
                    color=color, linewidth=2.0, label=f"Nœud {node}", alpha=0.8)
    else:
        for idx, col in enumerate(data_cols[:12]):
            color = CURVE_COLORS[idx % len(CURVE_COLORS)]
            ax.plot(df[time_col], df[col], color=color, linewidth=2.0, label=col, alpha=0.8)

    ax.set_title(title, fontsize=13, fontweight='bold', color=COLORS['text'], pad=12)
    ax.set_xlabel('Temps (h)', fontsize=11, fontweight='medium')
    ax.set_ylabel(y_label, fontsize=11, fontweight='medium')
    ax.grid(True, alpha=0.3, color=COLORS['grid'])
    ax.legend(loc='best', fontsize=9, framealpha=0.9)

    if y_limits:
        ax.set_ylim(y_limits)

    if thresholds:
        for thresh in thresholds:
            ax.axhline(y=thresh, color='red', linestyle='--', alpha=0.5, linewidth=1)

    plt.tight_layout()
    fig.savefig(output_path, dpi=PRINT_DPI, bbox_inches='tight',
                facecolor=COLORS['bg'], edgecolor='none')
    plt.close(fig)
    return True


def improve_heatmap(csv_path: Path, output_path: Path,
                    seuil_min: float = 20.0, seuil_max: float = 70.0,
                    title: str = "Heatmap de non-conformité de pression") -> bool:
    """Améliore le heatmap de non-conformité."""
    import pandas as pd
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np

    PRINT_DPI = 300
    A4_LANDSCAPE = (11.69, 8.27)
    COLORS = {'text': '#1e293b'}

    if not csv_path.exists():
        return False

    try:
        df = pd.read_csv(csv_path, comment='#')
    except Exception:
        return False

    if df.empty or 'noeud' not in df.columns:
        return False

    time_cols = [c for c in df.columns if c not in ['noeud', 'conduite_ref', 'source', 'cible']
                 and df[c].dtype in ['float64', 'int64']]

    if not time_cols:
        return False

    nodes = df['noeud'].values[:20]
    matrix = df[time_cols].values[:20]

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

    plt.tight_layout()
    fig.savefig(output_path, dpi=PRINT_DPI, bbox_inches='tight',
                facecolor='white', edgecolor='none')
    plt.close(fig)
    return True
