from decimal import Decimal

SECTIONS = ["hortifruti", "mercearia", "padaria", "limpeza", "higiene", "carnes", "frios e laticínios", "congelados", "outros"]
UNITS = ["un", "kg", "g", "L", "ml", "pacote", "caixa"]
# Receipt units (any case) to our canonical ones.
UNIT_MAP = {
    "un": "un",
    "kg": "kg",
    "g": "g",
    "gr": "g",
    "l": "L",
    "lt": "L",
    "ml": "ml",
    "pc": "pacote",
    "pct": "pacote",
    "cx": "caixa",
}

# Suggestion rule (proposed numbers, tune with real data)
MIN_PURCHASES, DUE_RATIO, MAX_DEVIATION = 4, Decimal("0.9"), Decimal("0.35")
