"""Spanish text for the holder: numbers, money and short labels. Pure functions, shared by every outer layer."""

_SWAP_SEPARATORS = str.maketrans({",": ".", ".": ","})

TV_LABELS = {"none": "Sin TV", "series": "Series y cine", "football": "Fútbol", "full": "Series, cine y fútbol"}
TV_SUMMARIES = {"none": "sin TV", "series": "TV con series", "football": "TV con fútbol", "full": "TV con series y fútbol"}
DATA_LABELS = {"20gb": "20 GB", "unlimited": "ilimitadas"}


def decimal(value: float, decimals: int = 2) -> str:
    """1794.5 -> "1.794,50"."""
    return f"{value:,.{decimals}f}".translate(_SWAP_SEPARATORS)


def number(value: float) -> str:
    """12.5 -> "12,5", 22.0 -> "22"."""
    return f"{value:g}".replace(".", ",")


def euros(value: float) -> str:
    """Whole amounts without cents: 60 -> "60 €", 59.5 -> "59,50 €"."""
    return f"{decimal(value, 0 if float(value).is_integer() else 2)} €"


def months(count: int) -> str:
    return f"{count} mes" if count == 1 else f"{count} meses"


def of_last_months(count: int) -> str:
    """"del último mes", "de los últimos 3 meses"."""
    return "del último mes" if count == 1 else f"de los últimos {count} meses"


def fiber_label(mbps: int) -> str:
    if mbps == 0:
        return "Sin fibra"
    return f"{mbps // 1000} Gb" if mbps % 1000 == 0 else f"{mbps} Mb"


def lines_label(lines: int, data: str) -> str:
    if lines == 0:
        return "Sin móvil"
    noun = "línea" if lines == 1 else "líneas"
    data_label = "ilimitada" if lines == 1 and data == "unlimited" else DATA_LABELS[data]
    return f"{lines} {noun} {data_label}"
