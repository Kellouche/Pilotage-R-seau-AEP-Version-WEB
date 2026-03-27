import sys
from pathlib import Path

target = Path(r"d:\Pilotage-Réseau-AEP-Version-WEB-main\templates\simulation_v2\_scripts.html")
content = target.read_text(encoding='utf-8')

bad_block = """                        [blob.type]: blob
            return {"""

good_block = """                        [blob.type]: blob
                    })
                ]);
                
                alert('Image copiée dans le presse-papier !');
            } catch (error) {
                console.error('Erreur copie:', error);
                alert('Erreur lors de la copie dans le presse-papier.');
            }
        }

        function toggleStyleCustomizer() {
            const panel = document.getElementById('styleCustomizer');
            const willShow = panel.classList.contains('d-none');
            panel.classList.toggle('d-none');
            if (willShow) {
                const styleSelect = document.getElementById('exportStyleSelect');
                const selectedStyle = styleSelect ? styleSelect.value : null;
                if (selectedStyle && currentStylesConfig && currentStylesConfig[selectedStyle]) {
                    applyStyleToCustomizer(currentStylesConfig[selectedStyle]);
                }
            }
        }

        function onStyleSelectChange(styleName) {
            const panel = document.getElementById('styleCustomizer');
            if (!panel.classList.contains('d-none') && currentStylesConfig && currentStylesConfig[styleName]) {
                applyStyleToCustomizer(currentStylesConfig[styleName]);
            }
        }

        function resetStyleOverrides() {
            const styleSelect = document.getElementById('exportStyleSelect');
            const selectedStyle = styleSelect ? styleSelect.value : null;
            if (selectedStyle && currentStylesConfig && currentStylesConfig[selectedStyle]) {
                applyStyleToCustomizer(currentStylesConfig[selectedStyle]);
            }
        }

        function applyStyleToCustomizer(styleConfig) {
            const layout = styleConfig.layout || {};
            const quality = styleConfig.image_quality || {};
            const fonts = styleConfig.fonts || {};
            const lang = styleConfig.language || {};

            // Forcer le décochage par défaut pour correspondre au besoin de recadrage strict (sans titre/footer)
            document.getElementById('overrideShowTitle').checked = false;
            document.getElementById('overrideShowHeader').checked = false;
            document.getElementById('overrideShowFooter').checked = false;
            document.getElementById('overrideShowBranding').checked = false;
            document.getElementById('overrideDpi').value = quality.dpi || 300;
            document.getElementById('overrideLocale').value = lang.locale || 'fr';
            document.getElementById('overrideFontFamily').value = fonts.family || 'DejaVu Sans';
            document.getElementById('overrideTitleSize').value = fonts.title_size || 12;
            document.getElementById('overrideBgColor').value = quality.facecolor || '#ffffff';
        }

        function getStyleOverrides() {
            return {"""

if bad_block in content:
    new_content = content.replace(bad_block, good_block)
    target.write_text(new_content, encoding='utf-8')
    print("SUCCESS: UI script patched.")
else:
    print("ERROR: Bad block not found.")
