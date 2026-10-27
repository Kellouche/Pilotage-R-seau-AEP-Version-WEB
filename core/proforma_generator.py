#!/usr/bin/env python3
"""
Module core.proforma_generator : Génération des factures proforma officielles en PDF.
Conforme aux normes B2B / B2G en Algérie (Dinars Algériens - DZD) pour les régies (ADE, SEAAL, SEOR),
directions de l'hydraulique et bureaux d'études techniques (BET).
"""

import io
from datetime import datetime
from typing import Optional
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable


def generate_proforma_pdf(
    org_name: str,
    contact_name: str,
    contact_email: str,
    plan: str = "bet",
    duration_months: int = 12,
    proforma_ref: Optional[str] = None,
) -> bytes:
    """
    Génère le document PDF d'une Facture Proforma officielle.

    Args:
        org_name: Raison sociale de l'organisation cliente.
        contact_name: Nom du responsable ou contact administratif.
        contact_email: Email de contact.
        plan: Formule demandée ('bet', 'exploitation', 'education').
        duration_months: Durée d'engagement (6, 12, 24, 36).
        proforma_ref: Référence personnalisée optionnelle.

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
    ref = proforma_ref or f"PROFORMA-{now.year}-{now.month:02d}-{now.strftime('%H%M')}"

    # 1. En-tête : Informations Légales HydroPilot & Référence
    header_data = [
        [
            Paragraph(
                "<b>HydroPilot Solutions SAS</b><br/>"
                "Plateforme SaaS de Modélisation & Optimisation AEP<br/>"
                "Registre du Commerce (RC) : 16/00-0987654B20<br/>"
                "NIF : 002016098765432 — NIS : 002016098765432<br/>"
                "RIB BNA (Agence Alger-Centre) : 001 00624 0300 000123 45",
                normal_style
            ),
            Paragraph(
                f"<font color='#0369a1' size='14'><b>FACTURE PROFORMA</b></font><br/>"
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
    client_data = [
        [
            Paragraph("<b>CLIENT / ORGANISATION DESTINATAIRE :</b>", bold_style),
            Paragraph("<b>CONDITIONS DE RÈGLEMENT & LIVRAISON :</b>", bold_style)
        ],
        [
            Paragraph(
                f"<b>Organisme :</b> {org_name}<br/>"
                f"<b>Contact Référent :</b> {contact_name or 'Direction Technique / Marchés'}<br/>"
                f"<b>Email :</b> {contact_email or 'contact@client.dz'}",
                normal_style
            ),
            Paragraph(
                "Mode : Bon de Commande Administratif ou Virement Bancaire<br/>"
                "Devise : Dinars Algériens (DZD / DA)<br/>"
                "Délai d'activation : Immédiat à réception du Bon de Commande",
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

    # 3. Détail des Prestations
    clean_plan = plan.lower().strip()
    if clean_plan == "exploitation":
        plan_label = "Abonnement HydroPilot Exploitation & Régies Publiques (Illimité)"
        plan_desc = (
            "Accès illimité pour régie publique d'eau (ADE, SEAAL, SEOR). "
            "Modélisation dynamique multi-scénarios, diagnostic pression/énergie, optimisation Sonelgaz, "
            "calcul des chemins critiques, rapports d'audit certifiés sans filigrane, télégestion temps réel."
        )
        monthly_ht = 150000.0
    elif clean_plan == "education":
        plan_label = "Abonnement HydroPilot Académique & Recherche"
        plan_desc = "Accès conventionné laboratoires universitaires et enseignement supérieur AEP."
        monthly_ht = 0.0
    else:
        plan_label = "Abonnement HydroPilot Bureau d'Études Techniques (BET)"
        plan_desc = (
            "Formule professionnelle pour bureaux d'études et ingénierie AEP. "
            "Diagnostics hydrauliques complets, profils de chute de pression, calcul des branches critiques, "
            "exports EPANET et fiches de synthèse décisionnelle."
        )
        monthly_ht = 35000.0

    total_ht = monthly_ht * duration_months
    remise_text = ""
    if clean_plan == "bet" and duration_months >= 12:
        remise_pct = 10
        remise_amt = total_ht * 0.10
        total_ht -= remise_amt
        remise_text = f" (Remise annuelle de {remise_pct}% appliquée pour engagement ferme >= 12 mois)"

    tva = total_ht * 0.19
    total_ttc = total_ht + tva

    # 4. Tableau des Postes
    items_header = [
        Paragraph("<b>Désignation de la Prestation Logicielle</b>", bold_style),
        Paragraph("<b>Période</b>", bold_style),
        Paragraph("<b>P.U. Mensuel HT</b>", bold_style),
        Paragraph("<b>Montant HT (DZD)</b>", bold_style),
    ]
    items_row = [
        Paragraph(f"<b>{plan_label}</b><br/><font color='#475569'>{plan_desc}{remise_text}</font>", normal_style),
        Paragraph(f"<b>{duration_months} mois</b>", normal_style),
        Paragraph(f"{monthly_ht:,.2f} DA".replace(',', ' '), normal_style),
        Paragraph(f"<b>{total_ht:,.2f} DA</b>".replace(',', ' '), normal_style),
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
        ["Total Général Hors Taxes (HT) :", f"{total_ht:,.2f} DA".replace(',', ' ')],
        ["Taxe sur la Valeur Ajoutée (T.V.A. 19.00%) :", f"{tva:,.2f} DA".replace(',', ' ')],
        ["TOTAL GÉNÉRAL TOUTES TAXES COMPRISES (TTC) :", f"{total_ttc:,.2f} DA".replace(',', ' ')],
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
    mention_text = f"Arrêté la présente facture proforma à la somme totale TTC de <b>{total_ttc:,.2f} Dinars Algériens (DZD)</b>.".replace(',', ' ')
    story.append(Paragraph(mention_text, normal_style))
    story.append(Spacer(1, 14))

    # 7. Instructions pour l'engagement & Signature
    footer_data = [
        [
            Paragraph(
                "<b>Procédure d'Engagement & Souscription :</b><br/>"
                "1. Établir votre Bon de Commande administratif en mentionnant la référence <b>" + ref + "</b>.<br/>"
                "2. Transmettre le document scanné visé et tamponné sur votre portail <i>Licence & Facturation</i>.<br/>"
                "3. Dès réception, votre licence officielle et votre clé d'activation sont activées immédiatement.",
                normal_style
            ),
            Paragraph(
                "<b>Pour HydroPilot Solutions SAS</b><br/>"
                "Direction Commerciale & Relations Marchés<br/><br/>"
                "<i>Document officiel proforma établi pour valoir ce que de droit.</i>",
                normal_style
            )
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

