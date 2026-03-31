# ============================================================
# Makefile — Gabarit PDF professionnel pour documents français
# ============================================================
#
# Usage :
#   make pdf INPUT=mon_document.md
#   make pdf INPUT=mon_document.md OUTPUT=sortie.pdf
#   make example
#   make validate INPUT=mon_document.md
#   make clean
#
# ============================================================

# Configuration
PYTHON     ?= python
INPUT      ?= document.md
OUTPUT     ?= $(basename $(INPUT)).pdf
LOGO       ?=
TITLE      ?=
AUTHOR     ?=
SCRIPT_DIR  = $(dir $(abspath $(lastword $(MAKEFILE_LIST))))

# Pandoc (optionnel, si installé)
PANDOC     ?= pandoc
PANDOC_ENGINE ?= xelatex

.PHONY: pdf example validate clean all pandoc-pdf help

help:
	@echo "============================================================"
	@echo " Gabarit PDF — Documents français professionnels"
	@echo "============================================================"
	@echo ""
	@echo " Commandes disponibles :"
	@echo ""
	@echo "  make pdf INPUT=fichier.md"
	@echo "    Génère un PDF à partir du Markdown (moteur Python/reportlab)"
	@echo ""
	@echo "  make pandoc-pdf INPUT=fichier.md"
	@echo "    Génère un PDF via Pandoc + XeLaTeX (nécessite LaTeX)"
	@echo ""
	@echo "  make example"
	@echo "    Génère le PDF d'exemple"
	@echo ""
	@echo "  make validate INPUT=fichier.md"
	@echo "    Vérifie la capitalisation française des titres"
	@echo ""
	@echo "  make clean"
	@echo "    Supprime les fichiers générés"
	@echo ""
	@echo " Paramètres optionnels :"
	@echo "  LOGO=logo.png    Logo pour la page de couverture"
	@echo "  TITLE=\"Titre\"    Titre principal"
	@echo "  AUTHOR=\"Auteur\"  Nom de l'auteur"
	@echo "  OUTPUT=out.pdf   Nom du fichier de sortie"
	@echo ""

# --- Génération PDF avec Python/reportlab ---
pdf:
	$(PYTHON) $(SCRIPT_DIR)generate_pdf.py "$(INPUT)" "$(OUTPUT)" \
		$(if $(LOGO),--logo "$(LOGO)") \
		$(if $(TITLE),--title "$(TITLE)") \
		$(if $(AUTHOR),--author "$(AUTHOR)")

# --- Génération PDF avec Pandoc + LaTeX ---
pandoc-pdf:
	$(PANDOC) "$(INPUT)" -o "$(OUTPUT)" \
		--template="$(SCRIPT_DIR)templates/template.tex" \
		--pdf-engine=$(PANDOC_ENGINE) \
		-V lang=fr \
		-V geometry:margin=2.5cm \
		-V fontsize=11pt \
		-V documentclass=scrartcl \
		-V toc=true \
		$(if $(LOGO),-V logo="$(LOGO)") \
		$(if $(TITLE),-V title="$(TITLE)") \
		$(if $(AUTHOR),-V author="$(AUTHOR)")

# --- Exemple ---
example:
	$(PYTHON) $(SCRIPT_DIR)generate_pdf.py \
		"$(SCRIPT_DIR)examples/EXEMPLE_GUIDE_EXPLOITATION.md" \
		"$(SCRIPT_DIR)examples/EXEMPLE_GUIDE_EXPLOITATION.pdf"

# --- Validation de la capitalisation ---
validate:
	$(PYTHON) $(SCRIPT_DIR)validate_capitalization.py "$(INPUT)"

# --- Nettoyage ---
clean:
	rm -f $(SCRIPT_DIR)examples/*.pdf
	rm -f $(OUTPUT)
	@echo "Nettoyage terminé."

all: pdf
