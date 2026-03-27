AUTHOR_NAME = "Dr Kellouche Abdelhakim"
PROGRAM_NAME = "HydroPilot Multi-Agents AEP"


def add_branding_header(fig, ax=None, fontsize=9, color="#6b7280", y_offset=0.0):
    """
    Ajoute le branding 'PROGRAM_NAME | AUTHOR_NAME'.
    Si 'ax' est fourni (ex: axe footer du nouveau layout), le texte est placé relativement à cet axe.
    Sinon, utilise un positionnement absolu sur la figure (bas-droite).
    """
    signature = f"{PROGRAM_NAME} | {AUTHOR_NAME}"
    
    if ax is not None:
        # Placement dans l'axe fourni (généralement le footer)
        ax.text(
            0.99,
            0.5,
            signature,
            ha='right',
            va='center',
            transform=ax.transAxes,
            fontsize=fontsize,
            color=color,
            fontweight='normal',
        )
    else:
        # Positionnement absolu sur la figure (Fallback)
        fig.text(
            0.988,
            0.012 + float(y_offset or 0.0),
            signature,
            ha='right',
            va='bottom',
            fontsize=fontsize,
            color=color,
            fontweight='normal',
        )
