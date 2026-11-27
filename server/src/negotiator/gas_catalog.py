"""The simulated Spanish natural gas market: tariffs of five companies and the TUR reference (access tariff RL.2).

Prices are before taxes: a fixed term in euros per month and a variable term in euros per kWh. Taxes are added by
`negotiator.gas_bill`. Every term includes the tolls and charges (peajes y cargos) of RL.2, as a real bill shows them.
Free-market tariffs have a fixed price for 12 months; the TUR (regulated) has a variable term revised every quarter.

Self-contained on purpose: it does not depend on the market or the API (the protocol depends on it).
Retention is not here: it is the shared `retention.RetentionRule`, set per company in `seed.py`.
"""

from dataclasses import dataclass, replace
from datetime import date

# The tolls and charges of RL.2: the floor under every company's terms.
TOLL_FIXED_EUR_PER_MONTH = 2.50
TOLL_VARIABLE_EUR_PER_KWH = 0.0113


@dataclass(frozen=True)
class QuarterPrice:
    """The regulated variable price (euros per kWh) from `start` until the next quarter starts."""

    start: date
    eur_per_kwh: float


@dataclass(frozen=True)
class GasTariff:
    company_id: str
    company_name: str
    name: str
    fixed_eur_per_month: float
    variable_eur_per_kwh: float | None = None  # free-market tariffs only
    regulated_quarters: tuple[QuarterPrice, ...] = ()  # the TUR only, in chronological order
    permanence_months: int = 0

    def __post_init__(self) -> None:
        if (self.variable_eur_per_kwh is None) == (not self.regulated_quarters):
            raise ValueError("A gas tariff has either a fixed variable price or regulated quarters")

    @property
    def is_regulated(self) -> bool:
        """The TUR: its price is revised every quarter, so it is not fixed for 12 months."""
        return self.variable_eur_per_kwh is None

    @property
    def full_name(self) -> str:
        return f"{self.company_name} {self.name}"

    def variable_eur_per_kwh_on(self, day: date) -> float:
        """The variable price in force on `day`."""
        if self.variable_eur_per_kwh is not None:
            return self.variable_eur_per_kwh
        started = [quarter for quarter in self.regulated_quarters if quarter.start <= day]
        if not started:
            raise ValueError(f"No regulated price on {day}")
        return started[-1].eur_per_kwh

    def with_variable_discount(self, discount_pct: float, name: str) -> "GasTariff":
        """The same free-market tariff with the variable price lowered by `discount_pct` percent. Fixed term untouched."""
        if self.variable_eur_per_kwh is None:
            raise ValueError("Only free-market tariffs can be discounted")
        discounted = round(self.variable_eur_per_kwh * (1 - discount_pct / 100), 4)
        return replace(self, name=name, variable_eur_per_kwh=discounted)


# The holder today: Mockerdrola, no permanence.
MOCKERDROLA_GAS = GasTariff(
    company_id="mockerdrola",
    company_name="Mockerdrola",
    name="Gas Tarifa Fija",
    fixed_eur_per_month=9.20,
    variable_eur_per_kwh=0.0635,
)
FALSESA_GAS = GasTariff(
    company_id="falsesa",
    company_name="Falsesa",
    name="Gas Fijo",
    fixed_eur_per_month=8.50,
    variable_eur_per_kwh=0.0600,
)
FAKTURGY_GAS = GasTariff(
    company_id="fakturgy",
    company_name="Fakturgy",
    name="Gas Ahorro 12",
    fixed_eur_per_month=7.90,
    variable_eur_per_kwh=0.0573,
    permanence_months=12,
)
GALMOCK_GAS = GasTariff(
    company_id="galmock",
    company_name="Galmock",
    name="Gas Sin Permanencia",
    fixed_eur_per_month=8.00,
    variable_eur_per_kwh=0.0560,
)
FAKENOSA_GAS = GasTariff(
    company_id="fakenosa",
    company_name="Fakenosa",
    name="Gas Precio Fijo 12",
    fixed_eur_per_month=6.90,
    variable_eur_per_kwh=0.0530,
    permanence_months=12,
)

# The regulated reference, sold by the reference retailer (the one that sells the PVPC): TUR 2, for RL.2 consumers.
TUR = GasTariff(
    company_id="reference",
    company_name="Comercializadora de referencia",
    name="TUR 2 (tarifa regulada)",
    fixed_eur_per_month=5.66,
    regulated_quarters=(
        QuarterPrice(date(2025, 10, 1), 0.0447),
        QuarterPrice(date(2026, 1, 1), 0.0472),
        QuarterPrice(date(2026, 4, 1), 0.0361),
        QuarterPrice(date(2026, 7, 1), 0.0412),
        QuarterPrice(date(2026, 10, 1), 0.0504),
    ),
)

# The tariff the holder has today.
TODAY_GAS_TARIFF = MOCKERDROLA_GAS

GAS_CATALOGUE: tuple[GasTariff, ...] = (MOCKERDROLA_GAS, FALSESA_GAS, FAKTURGY_GAS, GALMOCK_GAS, FAKENOSA_GAS, TUR)
