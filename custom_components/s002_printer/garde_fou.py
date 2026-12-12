"""Garde-fou avant impression : batterie et volume du travail.

Pourquoi ce module existe : sur batterie seule, un travail de 75-87 Ko a fait
**redémarrer le nœud 4 fois sur 4** (cf. `references/alimentation-brownout.md` :
le C3 est alimenté par le port interne J1 de l'imprimante, donc par le même rail
que la tête thermique). L'intégration envoyait ce volume sans jamais regarder la
batterie, et rapportait ensuite un succès — le seul symptôme était une bande de
papier tronquée.

Ce module est volontairement sans dépendance à Home Assistant : il se teste seul.
"""

from __future__ import annotations

#: Au-delà de ce volume, un travail est considéré comme « long » (photo, page dense,
#: longue liste). Mesuré : 75-87 Ko ont échoué 4 fois sur 4 sur batterie.
SEUIL_JOB_LONG_OCTETS = 50_000

#: Batterie en dessous de laquelle un travail long est refusé sans `force: true`.
SEUIL_BATTERIE_PCT = 60


def verdict_preflight(
    batterie_pct: int | None,
    taille_octets: int,
    force: bool = False,
) -> tuple[bool, str | None]:
    """Dit si le travail peut partir, et pourquoi non.

    Règles, dans cet ordre :

    1. `force=True` passe toujours (l'utilisateur assume) ;
    2. batterie **inconnue** (`None`) : on laisse passer — on ne bloque pas sur une
       mesure absente, mais on ne prétend pas non plus que c'est sûr ;
    3. travail **court** : on laisse passer quelle que soit la batterie (le motif de
       validation de 12 Ko passe sans problème sur batterie) ;
    4. travail **long** + batterie sous le seuil : refus, avec la marche à suivre.

    Le refus est levé en `S002Error` par l'appelant : Home Assistant affiche donc une
    erreur explicite dans le service, au lieu d'un succès suivi d'une feuille tronquée.
    """
    if force:
        return True, None
    if batterie_pct is None:
        return True, None
    if taille_octets < SEUIL_JOB_LONG_OCTETS:
        return True, None
    if batterie_pct >= SEUIL_BATTERIE_PCT:
        return True, None
    taille = f"{taille_octets / 1024:.0f} Ko" if taille_octets >= 1024 else f"{taille_octets} o"
    return False, (
        f"impression de {taille} refusée : batterie à {batterie_pct} % "
        f"(seuil {SEUIL_BATTERIE_PCT} %). Un travail de cette taille sur batterie a déjà fait "
        "redémarrer le nœud (impression tronquée en silence). Brancher l'imprimante, ou "
        "relancer avec « force: true » en connaissance de cause."
    )


def verdict_brownout(
    uptime_avant: int | None,
    uptime_apres: int | None,
) -> tuple[bool, str | None]:
    """Détecte un redémarrage du nœud pendant le travail (donc un brownout probable).

    L'uptime du nœud doit **monter** entre le début et la fin du travail. S'il a reculé,
    le nœud a redémarré : le travail a été interrompu au milieu, même si le service a
    répondu sans erreur.

    `None` d'un côté ou de l'autre = pas de mesure : on ne conclut pas (pas de faux positif).
    """
    if uptime_avant is None or uptime_apres is None:
        return False, None
    if uptime_apres < uptime_avant:
        return True, (
            f"le nœud a redémarré pendant l'impression (uptime {uptime_avant} s → "
            f"{uptime_apres} s) : travail interrompu, très probablement un brownout "
            "d'alimentation. Vérifier la feuille et brancher l'imprimante."
        )
    return False, None
