"""Mise en forme à la française des nombres, des mois et des jours."""

NARROW_NO_BREAK_SPACE = " "
NO_BREAK_SPACE = " "

MONTH_ABBREVIATIONS = (
    "janv.", "févr.", "mars", "avr.", "mai", "juin",
    "juil.", "août", "sept.", "oct.", "nov.", "déc.",
)

DAY_ABBREVIATIONS = ("lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim.")
"""Jours dans l'ordre ISO (1 = lundi), comme ``dim_date.day_of_week``."""


def format_number(value, decimals=0):
    """Écrit un nombre à la française, par exemple 4 293 891 ou 27,15.

    Parameters
    ----------
    value : float
        Nombre à écrire.
    decimals : int, optional
        Nombre de décimales (0 par défaut).

    Returns
    -------
    str
        Le nombre, avec une espace fine insécable entre les milliers et une
        virgule décimale.
    """
    text = f"{value:,.{decimals}f}"
    return text.replace(",", NARROW_NO_BREAK_SPACE).replace(".", ",")


def format_compact(value, decimals=1):
    """Écrit un grand nombre en abrégé, par exemple 11,4 M ou 317,4 k.

    Parameters
    ----------
    value : float
        Nombre à écrire.
    decimals : int, optional
        Nombre de décimales après abréviation (1 par défaut).

    Returns
    -------
    str
        Le nombre suivi de k (milliers), M (millions) ou Md (milliards) ;
        en entier sous 1 000.
    """
    for threshold, suffix in ((1e9, "Md"), (1e6, "M"), (1e3, "k")):
        if abs(value) >= threshold:
            return (format_number(value / threshold, decimals)
                    + NO_BREAK_SPACE + suffix)
    return format_number(value)


def month_label(month_id):
    """Donne le nom court d'un mois, par exemple « oct. 2026 ».

    Parameters
    ----------
    month_id : int
        Mois au format AAAAMM, par exemple 202610.

    Returns
    -------
    str
        Le mois abrégé suivi de l'année.
    """
    year, month = divmod(int(month_id), 100)
    return f"{MONTH_ABBREVIATIONS[month - 1]} {year}"


def day_label(day_of_week):
    """Donne le nom court d'un jour de la semaine, par exemple « lun. ».

    Parameters
    ----------
    day_of_week : int
        Jour ISO, de 1 (lundi) à 7 (dimanche).

    Returns
    -------
    str
        Le jour abrégé.
    """
    return DAY_ABBREVIATIONS[int(day_of_week) - 1]
