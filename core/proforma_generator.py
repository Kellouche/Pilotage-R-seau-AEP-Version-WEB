#!/usr/bin/env python3
"""
Projet : HydroPilot SaaS (AEP)
Auteur : Dr Abdelhakim KELLOUCHE
Date de création : 2026-10-27
Date de modification : 2026-12-25
Objet : Génération des factures proforma officielles en PDF.
Conforme aux normes B2B / B2G en Algérie (Dinars Algériens - DZD) pour les entreprises de gestion des eaux et régies communales,
directions de l'hydraulique et bureaux d'études techniques (BET).
"""

import io
from datetime import datetime
from typing import Optional
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable

from core.quotas import get_plan_limits


def amount_to_french_words(amount: float) -> str:
    """
    Convertit un montant numérique en dinars algériens en toutes lettres selon les règles
    grammaticales françaises (norme de facturation algérienne).
    Exemple : 249900.0 -> 'Deux cent quarante-neuf mille neuf cents dinars algériens'
    """
    units = ['', 'un', 'deux', 'trois', 'quatre', 'cinq', 'six', 'sept', 'huit', 'neuf']
    teens = ['dix', 'onze', 'douze', 'treize', 'quatorze', 'quinze', 'seize', 'dix-sept', 'dix-huit', 'dix-neuf']
    tens = ['', 'dix', 'vingt', 'trente', 'quarante', 'cinquante', 'soixante', 'soixante', 'quatre-vingt', 'quatre-vingt']

    def _convert_below_hundred(num: int) -> str:
        if num < 10:
            return units[num]
        elif num < 20:
            return teens[num - 10]
        else:
            t = num // 10
            u = num % 10
            if t in (7, 9):
                prefix = tens[t]
                suffix = teens[u]
                if t == 7 and u == 1:
                    return 'soixante-et-onze'
                return f'{prefix}-{suffix}'
            else:
                prefix = tens[t]
                if u == 0:
                    return prefix + ('s' if prefix == 'quatre-vingt' else '')
                elif u == 1 and t != 8:
                    return f'{prefix}-et-un'
                else:
                    return f'{prefix}-{units[u]}'

    def _convert_below_thousand(num: int) -> str:
        if num < 100:
            return _convert_below_hundred(num)
        c = num // 100
        rem = num % 100
        c_str = 'cent' if c == 1 else f'{units[c]} cent'
        if rem == 0:
            return c_str + ('s' if c > 1 else '')
        else:
            return f'{c_str} {_convert_below_hundred(rem)}'

    def _convert_integer(n: int) -> str:
        if n == 0:
            return 'zéro'
        parts = []
        billions = n // 1000000000
        n %= 1000000000
        millions = n // 1000000
        n %= 1000000
        thousands = n // 1000
        rem = n % 1000

        if billions > 0:
            b_str = 'un milliard' if billions == 1 else f'{_convert_below_thousand(billions)} milliards'
            parts.append(b_str)
        if millions > 0:
            m_str = 'un million' if millions == 1 else f'{_convert_below_thousand(millions)} millions'
            parts.append(m_str)
        if thousands > 0:
            # « cent » et « vingt » ne prennent pas d's devant « mille » : deux cent mille, quatre-vingt mille.
            milliers = _convert_below_thousand(thousands)
            if thousands % 100 == 80 or (thousands >= 200 and thousands % 100 == 0):
                milliers = milliers.removesuffix('s')
            th_str = 'mille' if thousands == 1 else f'{milliers} mille'
            parts.append(th_str)
        if rem > 0:
            parts.append(_convert_below_thousand(rem))

        return ' '.join(parts)

    dinars = int(round(amount, 2))
    centimes = int(round((amount - dinars) * 100))
    if centimes < 0:
        centimes = 0

    dinars_words = _convert_integer(dinars)
    monnaie = 'dinars algériens' if dinars >= 2 else 'dinar algérien'
    if dinars >= 1000000 and dinars % 1000000 == 0:
        monnaie = 'de ' + monnaie   # un million de dinars
    res = f'{dinars_words[0].upper()}{dinars_words[1:]} {monnaie}'
    if centimes > 0:
        centimes_words = _convert_integer(centimes)
        res += f" et {centimes_words} centime{'s' if centimes > 1 else ''}"
    return res


def _montant(valeur: float) -> str:
    """449820.5 → « 449 820,50 »."""
    return f"{valeur:,.2f}".replace(',', ' ').replace('.', ',')


def _texte(valeur) -> str:
    """Texte venu d'un formulaire : ReportLab lit les balises, dont les images ; ici elles s'écrivent telles quelles."""
    return escape(str(valeur or ""))


def generate_proforma_pdf(
    org_name: str,
    contact_name: str,
    contact_email: str,
    plan: str = "bet",
    duration_months: int = 12,
    proforma_ref: Optional[str] = None,
    doc_type: str = "proforma",
) -> bytes:
    """
    Génère le document PDF officiel d'un Devis ou d'une Facture Proforma.

    Args:
        org_name: Raison sociale de l'organisation cliente ou prospect.
        contact_name: Nom du responsable ou contact administratif.
        contact_email: Email de contact.
        plan: Formule demandée ('bet' ou 'exploitation').
        duration_months: Durée d'engagement (6, 12, 24, 36 mois).
        proforma_ref: Référence personnalisée optionnelle.
        doc_type: 'devis' ou 'proforma' (définit l'en-tête et les mentions juridiques).

    Returns:
        Octets bruts du fichier PDF.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
    )

    styles = getSampleStyleSheet()

    bold_style = ParagraphStyle(
        'BoldText',
        parent=styles['Normal'],
        fontSize=9,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#1e293b'),
    )
    normal_style = ParagraphStyle(
        'NormalText',
        parent=styles['Normal'],
        fontSize=9,
        textColor=colors.HexColor('#334155'),
        leading=13,
    )

    story = []

    now = datetime.now()
    clean_type = "devis" if "devis" in doc_type.lower() else "proforma"
    prefix = "DEV" if clean_type == "devis" else "PROFORMA"
    org_name, contact_name, contact_email = _texte(org_name), _texte(contact_name), _texte(contact_email)
    ref = _texte(proforma_ref) or f"{prefix}-{now.year}-{now.month:02d}-{now.strftime('%H%M%S')}"

    doc_title = "DEVIS ESTIMATIF OFFICIEL" if clean_type == "devis" else "FACTURE PROFORMA"
    doc_badge_color = "#0284c7" if clean_type == "devis" else "#0369a1"

    # 1. En-tête : Informations Légales HydroPilot & Référence
    header_data = [
        [
            Paragraph(
                "<b>HydroPilot Solutions SAS</b><br/>"
                "Plateforme SaaS de modélisation et d'optimisation AEP<br/>"
                "Registre du Commerce (RC) : 16/00-0987654B20<br/>"
                "NIF : 002016098765432 — NIS : 002016098765432<br/>"
                "RIB BNA (Agence Alger-Centre) : 001 00624 0300 000123 45",
                normal_style
            ),
            Paragraph(
                f"<font color='{doc_badge_color}' size='14'><b>{doc_title}</b></font><br/>"
                f"<b>N° Réf :</b> <font color='#0f172a'><b>{ref}</b></font><br/>"
                f"<b>Date d'émission :</b> {now.strftime('%d/%m/%Y')}<br/>"
                f"<b>Validité de l'offre :</b> 60 jours calendaires",
                normal_style
            )
        ]
    ]
    header_table = Table(header_data, colWidths=[10 * cm, 8 * cm])
    header_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(header_table)
    story.append(HRFlowable(width="100%", thickness=1.5, color=colors.HexColor('#0284c7'), spaceAfter=14, spaceBefore=4))

    # 2. Bloc Client & Modalités
    delivery_mode = "Bon pour Accord sur devis ou Bon de Commande" if clean_type == "devis" else "Bon de Commande Administratif ou Virement Bancaire"
    client_data = [
        [
            Paragraph("<b>CLIENT / ORGANISATION DESTINATAIRE :</b>", bold_style),
            Paragraph("<b>RÈGLEMENT ET LIVRAISON :</b>", bold_style)
        ],
        [
            Paragraph(
                f"<b>Organisme :</b> {org_name}<br/>"
                f"<b>Contact Référent :</b> {contact_name or 'Direction Technique / Marchés'}<br/>"
                f"<b>Email :</b> {contact_email or 'contact@client.dz'}",
                normal_style
            ),
            Paragraph(
                f"Mode : {delivery_mode}<br/>"
                "Devise : Dinars Algériens (DZD / DA)<br/>"
                "Délai d'activation : Immédiat à validation administrative",
                normal_style
            )
        ]
    ]
    client_table = Table(client_data, colWidths=[10 * cm, 8 * cm])
    client_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
        ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(client_table)
    story.append(Spacer(1, 14))

    # 3. Détail des Prestations (Uniquement formules professionnelles marchandes)
    clean_plan = plan.lower().strip()
    if clean_plan in ("exploitation", "entreprise", "regie"):
        plan_label = "Abonnement HydroPilot, entreprises de gestion des eaux et régies communales"
        plan_desc = (
            "Nœuds, projets et comptes collaborateurs sans limite. Calculs EPANET, diagnostics de pression et d'énergie, "
            "chemins critiques, variantes de renforcement, optimisation énergétique du pompage, rapports sans filigrane."
        )
        monthly_ht = 75000.0
    else:
        # Formule BET par défaut ; les limites annoncées sont celles que le logiciel applique.
        limites = get_plan_limits("bet")
        plan_label = "Abonnement HydroPilot, bureau d'études techniques (BET)"
        noeuds = f"{limites['max_nodes']:,}".replace(',', ' ')
        plan_desc = (
            f"Réseaux jusqu'à {noeuds} nœuds, {limites['max_projects']} projets, {limites['max_members']} collaborateurs. "
            "Calculs EPANET, diagnostics, chemins critiques, redimensionnement normalisé des conduites, rapports sans filigrane."
        )
        monthly_ht = 35000.0

    total_ht = monthly_ht * duration_months
    remise_text = ""
    if clean_plan == "bet" and duration_months >= 12:
        remise_pct = 10
        remise_amt = total_ht * 0.10
        total_ht -= remise_amt
        remise_text = f" Remise de {remise_pct} % appliquée pour un engagement d'au moins 12 mois."

    tva = total_ht * 0.19
    total_ttc = total_ht + tva

    # 4. Tableau des Postes
    entete_style = ParagraphStyle('EnTete', parent=bold_style, textColor=colors.white)
    items_header = [
        Paragraph("<b>Désignation de la Prestation Logicielle</b>", entete_style),
        Paragraph("<b>Période</b>", entete_style),
        Paragraph("<b>P.U. Mensuel HT</b>", entete_style),
        Paragraph("<b>Montant HT (DZD)</b>", entete_style),
    ]
    items_row = [
        Paragraph(f"<b>{plan_label}</b><br/><font color='#475569'>{plan_desc}{remise_text}</font>", normal_style),
        Paragraph(f"<b>{duration_months} mois</b>", normal_style),
        Paragraph(f"{_montant(monthly_ht)} DA", normal_style),
        Paragraph(f"<b>{_montant(total_ht)} DA</b>", normal_style),
    ]

    items_table = Table([items_header, items_row], colWidths=[9 * cm, 2.3 * cm, 3.3 * cm, 3.4 * cm])
    items_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0284c7')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(items_table)
    story.append(Spacer(1, 14))

    # 5. Synthèse Financière
    totals_data = [
        ["Total Général Hors Taxes (HT) :", f"{_montant(total_ht)} DA"],
        ["Taxe sur la Valeur Ajoutée (TVA 19 %) :", f"{_montant(tva)} DA"],
        ["TOTAL GÉNÉRAL TOUTES TAXES COMPRISES (TTC) :", f"{_montant(total_ttc)} DA"],
    ]
    totals_table = Table(totals_data, colWidths=[11.5 * cm, 6.5 * cm])
    totals_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'RIGHT'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 9),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('TEXTCOLOR', (0, 2), (-1, 2), colors.HexColor('#0369a1')),
        ('LINEABOVE', (0, 2), (-1, 2), 1, colors.HexColor('#0284c7')),
    ]))
    story.append(totals_table)
    story.append(Spacer(1, 14))

    # 6. Arrêté en toutes lettres
    montant_en_lettres = amount_to_french_words(total_ttc)
    formatted_numeric = f"{_montant(total_ttc)} DA TTC"
    doc_nom = "le présent devis estimatif" if clean_type == "devis" else "la présente facture proforma"
    mention_text = f"Arrêté {doc_nom} à la somme totale de : <b>{montant_en_lettres}</b> ({formatted_numeric})."
    story.append(Paragraph(mention_text, normal_style))
    story.append(Spacer(1, 14))

    # 7. Instructions pour l'engagement & Signature
    if clean_type == "devis":
        footer_instructions = (
            "<b>Procédure de Validation du Devis :</b><br/>"
            "1. Pour acceptation, apposer la mention manuscrite « Bon pour Accord », date, cachet et signature.<br/>"
            "2. Retourner l'exemplaire signé ou établir votre Bon de Commande avec la référence <b>" + ref + "</b>.<br/>"
            "3. Dès transmission, votre accès et votre clé de licence sont activés."
        )
        footer_sign = (
            "<b>Pour acceptation du Devis :</b><br/>"
            "<i>Mention manuscrite « Bon pour Accord », cachet et signature autorisée</i>"
        )
    else:
        footer_instructions = (
            "<b>Procédure d'engagement et de souscription :</b><br/>"
            "1. Établir votre Bon de Commande administratif en mentionnant la référence <b>" + ref + "</b>.<br/>"
            "2. Transmettre le document scanné visé et tamponné sur votre portail <i>Licence et facturation</i>.<br/>"
            "3. Dès réception, votre licence officielle et votre clé d'activation sont activées immédiatement."
        )
        footer_sign = (
            "<b>Pour HydroPilot Solutions SAS</b><br/>"
            "Direction commerciale et relations marchés<br/><br/>"
            "<i>Document officiel proforma établi pour valoir ce que de droit.</i>"
        )

    footer_data = [
        [
            Paragraph(footer_instructions, normal_style),
            Paragraph(footer_sign, normal_style)
        ]
    ]
    footer_table = Table(footer_data, colWidths=[11 * cm, 7 * cm])
    footer_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
        ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(footer_table)

    doc.build(story)
    return buffer.getvalue()


def generate_purchase_order_pdf(order) -> bytes:
    """
    Génère un document PDF officiel attestant du Bon de Commande / Engagement Budgétaire
    pour une organisation abonnée (utilisé pour prévisualisation et archivage).
    Prend en compte l'état d'approbation ou de rejet avec motif explicatif officiel.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
    )

    styles = getSampleStyleSheet()

    bold_style = ParagraphStyle(
        'POBoldText',
        parent=styles['Normal'],
        fontSize=9,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#1e293b'),
    )
    normal_style = ParagraphStyle(
        'PONormalText',
        parent=styles['Normal'],
        fontSize=9,
        textColor=colors.HexColor('#334155'),
        leading=13,
    )
    title_style = ParagraphStyle(
        'POTitle',
        parent=styles['Normal'],
        fontSize=14,
        fontName='Helvetica-Bold',
        textColor=colors.HexColor('#0f172a'),
        alignment=1,
        spaceAfter=15,
    )

    story = []

    order_ref = _texte(getattr(order, 'order_ref', 'BC-OFFICIEL'))
    entity_name = _texte(getattr(order, 'entity_name', 'Client HydroPilot'))
    contact_name = _texte(getattr(order, 'contact_name', '')) or 'Direction Technique'
    contact_email = _texte(getattr(order, 'contact_email', '')) or 'contact@client.dz'
    target_plan = _texte(getattr(order, 'target_plan', 'bet').upper())
    duration_months = getattr(order, 'duration_months', 12)
    amount_dzd = float(getattr(order, 'amount_dzd', 0.0) or 0.0)
    created_at = getattr(order, 'created_at', datetime.now())
    created_str = created_at.strftime('%d/%m/%Y') if hasattr(created_at, 'strftime') and created_at else str(created_at)
    status_raw = str(getattr(order, 'status', 'approved')).lower()
    token = getattr(order, 'license_token', None)

    if status_raw == 'approved':
        status_display = "<font color='#16a34a'><b>VALIDÉ / CONFORME</b></font>"
    elif status_raw == 'rejected':
        status_display = "<font color='#dc2626'><b>REJETÉ / NON CONFORME</b></font>"
    else:
        status_display = "<font color='#d97706'><b>EN ATTENTE D'INSTRUCTION</b></font>"

    # 1. En-tête officiel
    header_data = [
        [
            Paragraph(
                "<b>RÉPUBLIQUE ALGÉRIENNE DÉMOCRATIQUE ET POPULAIRE</b><br/>"
                "<b>ÉTABLISSEMENT CONTRACTANT / SOUSCRIPTEUR</b><br/>"
                f"<b>{entity_name}</b><br/>"
                f"Contact responsable : {contact_name} ({contact_email})",
                normal_style
            ),
            Paragraph(
                f"<b>BON DE COMMANDE ADMINISTRATIF</b><br/>"
                f"Réf. Engagement : <font color='#0284c7'><b>{order_ref}</b></font><br/>"
                f"Date d'émission : <b>{created_str}</b><br/>"
                f"Statut d'instruction : {status_display}",
                normal_style
            )
        ]
    ]
    t_header = Table(header_data, colWidths=[10 * cm, 8 * cm])
    t_header.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    story.append(t_header)
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor('#0284c7'), spaceAfter=14))

    # 2. Titre central
    story.append(Paragraph("ENGAGEMENT DE COMMANDE — LICENCE HYDROPILOT SAAS", title_style))

    # 3. Tableau des prestations
    table_data = [
        [
            Paragraph("<b>Désignation de la Souscription</b>", bold_style),
            Paragraph("<b>Formule</b>", bold_style),
            Paragraph("<b>Période</b>", bold_style),
            Paragraph("<b>Montant TTC</b>", bold_style),
        ],
        [
            Paragraph(
                f"Abonnement SaaS HydroPilot Réseau AEP<br/>"
                f"<font size='8' color='#64748b'>Calculs hydrauliques EPANET, diagnostics et rapports, dans les limites de la formule souscrite.</font>",
                normal_style
            ),
            Paragraph(f"<b>{target_plan}</b>", normal_style),
            Paragraph(f"<b>{duration_months} mois</b>", normal_style),
            Paragraph(f"<b>{_montant(amount_dzd)} DA</b>", bold_style),
        ]
    ]
    main_table = Table(table_data, colWidths=[9 * cm, 3 * cm, 3 * cm, 3 * cm])
    main_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f1f5f9')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    story.append(main_table)
    story.append(Spacer(1, 14))

    # 4. Montant en toutes lettres
    montant_lettres = amount_to_french_words(amount_dzd)
    story.append(Paragraph(f"Montant total engagé : <b>{montant_lettres}</b> ({_montant(amount_dzd)} DA).", normal_style))
    story.append(Spacer(1, 14))

    # 5. Bloc de REJET avec Motif Officiel si statut rejeté
    if status_raw == 'rejected':
        admin_notes = _texte(getattr(order, 'admin_notes', '')) or 'Dossier non conforme aux exigences administratives ou signature manquante.'
        validated_at = getattr(order, 'validated_at', None)
        date_rejet = validated_at.strftime('%d/%m/%Y à %H:%M') if hasattr(validated_at, 'strftime') and validated_at else created_str

        rejection_data = [[
            Paragraph(
                f"<font color='#991b1b' size='11'><b>DÉCISION DU CONTRÔLE ADMINISTRATIF : DOSSIER REJETÉ</b></font><br/>"
                f"<font size='8' color='#7f1d1d'>Date de notification du rejet : <b>{date_rejet}</b></font><br/><br/>"
                f"<b>MOTIF OFFICIEL DU REJET :</b><br/>"
                f"<font size='9' color='#0f172a'><i>« {admin_notes} »</i></font><br/><br/>"
                f"<font size='8' color='#64748b'><b>Recommandation :</b> Le bon de commande n'a pas pu être validé en l'état. Veuillez corriger les remarques mentionnées ci-dessus et soumettre un nouveau document signé et visé.</font>",
                normal_style
            )
        ]]
        t_rejection = Table(rejection_data, colWidths=[18 * cm])
        t_rejection.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#fef2f2')),
            ('BOX', (0, 0), (-1, -1), 1.5, colors.HexColor('#ef4444')),
            ('TOPPADDING', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
            ('LEFTPADDING', (0, 0), (-1, -1), 12),
            ('RIGHTPADDING', (0, 0), (-1, -1), 12),
        ]))
        story.append(t_rejection)
        story.append(Spacer(1, 14))

    # 6. Clé d'activation si existante (dossier approuvé)
    elif token:
        token_data = [[
            Paragraph(f"<b>CLÉ OFFICIELLE D'ACTIVATION ATTRIBUÉE :</b><br/><font size='10' face='Courier-Bold' color='#0f766e'>{token}</font>", normal_style)
        ]]
        t_token = Table(token_data, colWidths=[18 * cm])
        t_token.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f0fdf4')),
            ('BOX', (0, 0), (-1, -1), 1, colors.HexColor('#16a34a')),
            ('TOPPADDING', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('LEFTPADDING', (0, 0), (-1, -1), 10),
        ]))
        story.append(t_token)
        story.append(Spacer(1, 14))

    # 7. Cachet et visa
    if status_raw == 'rejected':
        visa_right = Paragraph("<b>Visa de Contrôle Plateforme HydroPilot</b><br/><br/><font color='#dc2626'><b>DOSSIER NON VALIDÉ / REJETÉ</b></font><br/><br/><i>Motif notifié à l'organisme souscripteur</i>", normal_style)
    elif status_raw == 'approved':
        visa_right = Paragraph("<b>Visa de Contrôle Plateforme HydroPilot</b><br/><br/><font color='#16a34a'><b>DOSSIER CONFORME ET APPROUVÉ</b></font><br/><br/><i>Conforme pour exécution et déploiement</i>", normal_style)
    else:
        visa_right = Paragraph("<b>Visa de Contrôle Plateforme HydroPilot</b><br/><br/><font color='#d97706'><b>EN COURS D'INSTRUCTION</b></font><br/><br/><i>En attente du visa administratif</i>", normal_style)

    visa_data = [
        [
            Paragraph("<b>Visa de l'Ordonnateur / Client</b><br/><br/><br/><i>Cachet et signature autorisée</i>", normal_style),
            visa_right
        ]
    ]
    t_visa = Table(visa_data, colWidths=[9 * cm, 9 * cm])
    t_visa.setStyle(TableStyle([
        ('BOX', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#f8fafc')),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 16),
        ('LEFTPADDING', (0, 0), (-1, -1), 10),
    ]))
    story.append(t_visa)

    doc.build(story)
    return buffer.getvalue()
