import os
import sys
import matplotlib.pyplot as plt
from pathlib import Path

# Ajout du chemin pour importer depuis core
project_root = Path(__file__).resolve().parent
sys.path.append(str(project_root))

from core.plot_layout import create_flexible_figure, create_flexible_dual_figure
from core.network_map import export_non_conformity_map
from core.pressure_profiles import plot_pressure_profiles
from core.branding import add_branding_header

def test_flexible_map_export(inp_path):
    """Teste l'export de carte avec différents profils."""
    print("\n--- Test Export Carte ---")
    profiles = ["STANDARD", "ARTICLE", "MINIMAL", "THESE"]
    
    # Données de test fictives
    node_non_conformity = [
        {"node": "Junction_1", "rate_pct": 15.5},
        {"node": "Junction_2", "rate_pct": 45.0}
    ]
    
    for profile in profiles:
        output_name = f"test_map_{profile.lower()}.png"
        print(f"Génération de la carte avec le profil: {profile} -> {output_name}")
        
        # On utilise une fonction réelle du projet
        export_non_conformity_map(
            inp_path, 
            node_non_conformity,
            output_path=output_name,
            export_profile=profile
        )

def test_flexible_pressure_profiles():
    """Teste l'export de profils de pression avec le nouveau layout."""
    print("\n--- Test Profils de Pression ---")
    
    # Données fictives
    data = {
        "time_hours": list(range(25)),
        "profiles": {
            "J1": {"pressures": [30 + i/2 for i in range(25)], "min_pressure": 30.0, "conformity_rate": 100},
            "J2": {"pressures": [25 - i/4 for i in range(25)], "min_pressure": 19.0, "conformity_rate": 80}
        },
        "pressure_min": 20.0,
        "pressure_max": 60.0,
        "network_name": "Réseau Test"
    }
    
    profiles = ["STANDARD", "ARTICLE", "MINIMAL"]
    for profile in profiles:
        output_name = f"test_press_profile_{profile.lower()}.png"
        print(f"Génération du profil de pression: {profile} -> {output_name}")
        plot_pressure_profiles(data, output_path=output_name, export_profile=profile)

def test_dual_layout_manual():
    """Teste manuellement la création d'un layout dual (Carte + Graphe)."""
    print("\n--- Test Layout Dual (Manuel) ---")
    axes_dict = create_flexible_dual_figure(profile="STANDARD", figsize=(16, 9))
    fig = axes_dict["fig"]
    ax_map = axes_dict["map"]
    ax_graph = axes_dict["graph"]
    ax_head = axes_dict.get("header")
    ax_foot = axes_dict.get("footer")
    
    # Simulation de contenu
    ax_map.text(0.5, 0.5, "ZONE CARTE", ha='center', va='center', fontsize=20, color='blue', alpha=0.3)
    ax_graph.text(0.5, 0.5, "ZONE GRAPHIQUE", ha='center', va='center', fontsize=20, color='red', alpha=0.3)
    
    if ax_head:
        ax_head.text(0.5, 0.5, "TITRE GLOBAL DUAL LAYOUT", ha='center', va='center', fontsize=14, fontweight='bold')
    
    if ax_foot:
        add_branding_header(fig, ax=ax_foot)
        
    output_path = "test_dual_layout_standard.png"
    fig.savefig(output_path, dpi=150, bbox_inches='tight')
    plt.close(fig)
    print(f"Fichier généré: {output_path}")

if __name__ == "__main__":
    # Chemin vers un fichier INP existant pour le test de carte
    inp_file = r"projects\AKID_LOTFI13-Base\data\AKID LOTFI13-Base.inp"
    
    if not os.path.exists(inp_file):
        print(f"Attention: Le fichier {inp_file} n'existe pas. Le test de carte sera ignoré.")
    else:
        test_flexible_map_export(inp_file)
        
    test_flexible_pressure_profiles()
    test_dual_layout_manual()
    
    print("\nTests terminés. Vérifiez les fichiers PNG générés à la racine.")
