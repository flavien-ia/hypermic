"""Petites fenêtres au-dessus de l'horloge.

Une notification Windows ne suffit pas : le mode « Ne pas déranger » les
masque toutes. Ces fenêtres s'affichent quoi qu'il arrive, sans prendre le
focus (on est souvent en train de parler), et se ferment seules.

- afficher() : début d'un enregistrement, avec la phrase pour prévenir.
- question() : le filet de sécurité a vu une visio qui ne s'enregistre pas.
- message() : une information importante (disque plein).
"""
import gc
import threading
import tkinter as tk

import win32api
import win32con
import win32gui

from ..langue import t

FOND = "#1f1f1f"
TEXTE = "#f2f2f2"
DISCRET = "#a8a8a8"
ROUGE = "#dc2828"
ORANGE = "#f0961a"
BLEU = "#2f6fdb"
GRIS = "#3a3a3a"


def _zone_de_travail():
    """Rectangle de l'écran principal hors barre des tâches."""
    moniteur = win32api.MonitorFromPoint((0, 0), win32con.MONITOR_DEFAULTTOPRIMARY)
    return win32api.GetMonitorInfo(moniteur)["Work"]


def _fenetre(pastille, titre, lignes, boutons, duree_ms, a_l_expiration=None):
    """lignes : [(texte, style)] ; boutons : [(libellé, couleur, action)]."""
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.configure(bg=FOND)
    fini = {"fait": False}

    cadre = tk.Frame(root, bg=FOND, padx=18, pady=14)
    cadre.pack()
    entete = tk.Frame(cadre, bg=FOND)
    entete.pack(anchor="w")
    tk.Label(entete, text="●", fg=pastille, bg=FOND, font=("Segoe UI", 12)).pack(side="left")
    tk.Label(entete, text=f"  {titre}", fg=TEXTE, bg=FOND, font=("Segoe UI Semibold", 11)).pack(side="left")
    for i, (texte, style) in enumerate(lignes):
        police = ("Segoe UI", 10, "italic") if style == "citation" else ("Segoe UI", 10)
        tk.Label(cadre, text=texte, fg=TEXTE if style == "citation" else DISCRET, bg=FOND, font=police,
                 wraplength=360, justify="left").pack(anchor="w", pady=((8 if i == 0 else 2), 0))

    rangee = tk.Frame(cadre, bg=FOND)
    rangee.pack(anchor="e", pady=(12, 0))

    def fermer_avec(action):
        def f(*_):
            if fini["fait"]:
                return
            fini["fait"] = True
            root.destroy()
            if action:
                # Hors de la boucle Tk : l'action peut ouvrir une autre fenêtre
                # (avertissement de début), qui aura alors son propre interpréteur.
                threading.Timer(0.5, action).start()
        return f

    for libelle, couleur, action in boutons:
        b = tk.Label(rangee, text=libelle, fg=TEXTE, bg=couleur, font=("Segoe UI", 10), padx=12, pady=5, cursor="hand2")
        b.pack(side="left", padx=(8, 0))
        b.bind("<Button-1>", fermer_avec(action))

    # En bas à droite, juste au-dessus de l'horloge.
    root.update_idletasks()
    _, _, droite, bas = _zone_de_travail()
    root.geometry(f"+{droite - root.winfo_reqwidth() - 12}+{bas - root.winfo_reqheight() - 12}")

    # Ne pas voler le focus à la visio : fenêtre « outil » qui ne s'active pas.
    hwnd = win32gui.GetParent(root.winfo_id())
    style = win32gui.GetWindowLong(hwnd, win32con.GWL_EXSTYLE)
    win32gui.SetWindowLong(hwnd, win32con.GWL_EXSTYLE,
                           style | win32con.WS_EX_TOOLWINDOW | win32con.WS_EX_NOACTIVATE | win32con.WS_EX_TOPMOST)

    root.after(duree_ms, fermer_avec(a_l_expiration))
    root.mainloop()
    # Libérer l'interpréteur Tcl dans le fil qui l'a créé, sinon Tcl proteste
    # (« async handler deleted by the wrong thread ») quand le ramasse-miettes passe ailleurs.
    del root
    gc.collect()


def _lancer(*args):
    threading.Thread(target=_fenetre, args=args, daemon=True, name="fenetre").start()


def afficher(application, annuler, compris=None):
    """Début d'un enregistrement. Sans bloquer l'appelant."""
    _lancer(
        ROUGE,
        t("Enregistrement en cours ({source})", source=application),
        [(t("Pense à prévenir tes interlocuteurs :"), "texte"),
         (t("« Je garde une transcription de l'échange pour mes notes, ça vous va ? »"), "citation")],
        [(t("Ne pas enregistrer"), GRIS, annuler), (t("Compris"), BLEU, compris)],
        15_000,
    )


def question(titre, message, enregistrer, ignorer, expirer=None):
    """Visio vue sans enregistrement : demander. Sans réponse en 2 min, on n'enregistre pas."""
    _lancer(
        ORANGE,
        titre,
        [(message, "texte")],
        [(t("Pas cette fois"), GRIS, ignorer), (t("Enregistrer"), BLEU, enregistrer)],
        120_000,
        expirer or ignorer,
    )


def message(titre, texte):
    """Une information importante (disque plein) : reste jusqu'au clic, 30 min au plus."""
    _lancer(ROUGE, titre, [(texte, "texte")], [(t("Compris"), BLEU, None)], 1_800_000)
