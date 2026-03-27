"""
Exemple de graphique haute qualité pour validation visuelle.
"""

import numpy as np
import matplotlib.pyplot as plt
from scipy.interpolate import UnivariateSpline
import matplotlib as mpl

mpl.rcParams['font.family'] = 'sans-serif'
mpl.rcParams['font.sans-serif'] = ['DejaVu Sans', 'Arial', 'Helvetica']
mpl.rcParams['axes.unicode_minus'] = False

def generate_example_data():
    np.random.seed(42)
    x = np.linspace(0, 24, 50)
    y1 = 35 + 8 * np.sin(x / 4) + np.random.normal(0, 0.5, len(x))
    y2 = 38 + 6 * np.cos(x / 3) + np.random.normal(0, 0.4, len(x))
    y3 = 32 + 10 * np.sin(x / 5 + 1) + np.random.normal(0, 0.6, len(x))
    return x, [y1, y2, y3], ["Capteur A", "Capteur B", "Capteur C"]

def smooth_curve(x, y, smoothing=0.5):
    spline = UnivariateSpline(x, y, s=smoothing)
    return spline(x)

x_data, y_data_list, labels = generate_example_data()

fig, ax = plt.subplots(figsize=(6, 4), dpi=100)

colors = ['#1f77b4', '#ff7f0e', '#2ca02c']
markers = ['o', 's', '^']

for i, (y_raw, label) in enumerate(zip(y_data_list, labels)):
    y_smooth = smooth_curve(x_data, y_raw, smoothing=1.0)
    ax.plot(x_data, y_smooth, 
            color=colors[i], 
            linewidth=2.2, 
            alpha=0.9, 
            label=label,
            marker=markers[i],
            markersize=4,
            markevery=5,
            markeredgecolor='white',
            markeredgewidth=0.5)

ax.axhline(y=30, color='#d62728', linestyle='--', linewidth=1.2, alpha=0.7, label='Seuil min')
ax.axhline(y=45, color='#2ca02c', linestyle='--', linewidth=1.2, alpha=0.7, label='Seuil max')

ax.set_xlabel("Temps (h)", fontsize=10, fontweight='medium', labelpad=6)
ax.set_ylabel("Pression (m)", fontsize=10, fontweight='medium', labelpad=6)

ax.set_xlim(-0.5, 24.5)
ax.set_ylim(25, 50)

ax.grid(True, alpha=0.25, linestyle='-', linewidth=0.5)
ax.set_axisbelow(True)

ax.spines['top'].set_visible(False)
ax.spines['right'].set_visible(False)
ax.spines['left'].set_linewidth(0.8)
ax.spines['bottom'].set_linewidth(0.8)

legend = ax.legend(
    loc='upper center',
    bbox_to_anchor=(0.5, -0.12),
    ncol=3,
    frameon=True,
    framealpha=0.9,
    edgecolor='#cccccc',
    fontsize=8,
    title_fontsize=8,
    columnspacing=1.2,
    labelspacing=0.4
)
legend.get_frame().set_linewidth(0.5)

plt.tight_layout()
plt.subplots_adjust(bottom=0.22)

output_path = r"D:\Pilotage-Réseau-AEP-Version-WEB-main\example_high_quality_graph.png"
fig.savefig(output_path, dpi=300, bbox_inches='tight', pad_inches=0.02, facecolor='white', edgecolor='none')
plt.close()

print(f"Graphique généré: {output_path}")
