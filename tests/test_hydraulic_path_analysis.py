"""
Tests pour le module d'analyse des chemins hydrauliques critiques.
"""
import unittest
from unittest.mock import Mock, patch, MagicMock
import sys
import os

# Ajouter le répertoire core au path pour importer le module
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'core'))

from hydraulic_path_analysis import analyze_critical_hydraulic_paths


class TestHydraulicPathAnalysis(unittest.TestCase):
    
    def test_ignore_same_terminal_paths(self):
        """Test que les chemins avec source et cible identiques sont ignorés."""
        
        # Mock des dépendances
        with patch('hydraulic_path_analysis.charger_reseau') as mock_charger, \
             patch('hydraulic_path_analysis._build_topology_with_lengths') as mock_build_topo, \
             patch('hydraulic_path_analysis._extract_pipe_properties') as mock_extract_props, \
             patch('hydraulic_path_analysis._shortest_path') as mock_shortest_path:
            
            # Configuration des mocks
            mock_wn = Mock()
            mock_wn.getNodeNameID.return_value = []
            mock_wn.getNodeElevations.return_value = []
            mock_charger.return_value = mock_wn
            mock_build_topo.return_value = ({}, {})
            mock_extract_props.return_value = {}
            
            # Simuler un cas où le shortest_path retourne un chemin même quand source == cible
            mock_shortest_path.return_value = ['node_A', 'link_1', 'node_A']  # Chemin factice
            
            # Données d'entrée
            pressure_results = {'node_A': [10.0, 12.0, 11.0]}
            critical_nodes = ['node_A']  # Le nœud critique est aussi une source
            sources = ['node_A']  # Même nœud que la cible
            time_hours = [0.0, 1.0, 2.0]
            
            # Appel de la fonction
            result = analyze_critical_hydraulic_paths(
                inp_path='dummy.inp',
                pressure_results=pressure_results,
                critical_nodes=critical_nodes,
                sources=sources,
                time_hours=time_hours
            )
            
            # Vérification : le résultat doit être vide car le chemin source==cible doit être ignoré
            self.assertEqual(result, {}, "Les chemins avec source et cible identiques doivent être ignorés")
            
            # Vérifier que _shortest_path a bien été appelé
            mock_shortest_path.assert_called_once()
    
    def test_keep_different_terminal_paths(self):
        """Test que les chemins avec source et cible différentes sont conservés."""
        
        # Mock des dépendances
        with patch('hydraulic_path_analysis.charger_reseau') as mock_charger, \
             patch('hydraulic_path_analysis._build_topology_with_lengths') as mock_build_topo, \
             patch('hydraulic_path_analysis._extract_pipe_properties') as mock_extract_props, \
             patch('hydraulic_path_analysis._shortest_path') as mock_shortest_path, \
             patch('hydraulic_path_analysis._analyze_path_segments') as mock_analyze_segments:
            
            # Configuration des mocks
            mock_wn = Mock()
            mock_wn.getNodeNameID.return_value = []
            mock_wn.getNodeElevations.return_value = []
            mock_charger.return_value = mock_wn
            mock_build_topo.return_value = ({}, {})
            mock_extract_props.return_value = {}
            
            # Simuler un chemin valide entre des nœuds différents
            mock_shortest_path.side_effect = [
                ['source_X', 'link_1', 'target_Y'],  # Premier appel : source_X -> target_Y
                None  # Deuxième appel : aucun autre chemin trouvé
            ]
            
            # Mock de l'analyse des segments
            mock_analyze_segments.return_value = {
                'total_length_m': 100.0,
                'total_head_loss_m': 5.0,
                'segments': [],
                'bottleneck_pipe': 'link_1',
                'bottleneck_reason': 'Diamètre insuffisant',
                'recommended_actions': ['Remplacer la conduite link_1']
            }
            
            # Données d'entrée
            pressure_results = {
                'source_X': [10.0, 12.0, 11.0],
                'target_Y': [8.0, 9.0, 8.5]
            }
            critical_nodes = ['target_Y']  # Nœud critique
            sources = ['source_X']  # Source différente
            time_hours = [0.0, 1.0, 2.0]
            
            # Appel de la fonction
            result = analyze_critical_hydraulic_paths(
                inp_path='dummy.inp',
                pressure_results=pressure_results,
                critical_nodes=critical_nodes,
                sources=sources,
                time_hours=time_hours
            )
            
            # Vérification : le résultat doit contenir le chemin analysé
            self.assertIn('target_Y', result, "Le chemin avec source et cible différentes doit être conservé")
            self.assertEqual(result['target_Y']['source'], 'source_X')
            self.assertEqual(result['target_Y']['target'], 'target_Y')
            self.assertEqual(result['target_Y']['path_length_m'], 100.0)
            self.assertEqual(result['target_Y']['total_head_loss_m'], 5.0)
            self.assertEqual(result['target_Y']['bottleneck_pipe'], 'link_1')


if __name__ == '__main__':
    unittest.main()