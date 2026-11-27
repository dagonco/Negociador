"""The simulated Spanish electricity market (catalogue v2): tariffs of four companies and the PVPC reference.

Prices are before taxes: energy in euros per kWh, power in euros per contracted kW and day (2.0TD, two power
periods). Taxes are added by `negotiator.electricity_bill`. Fixed tariffs have prices; indexed tariffs follow the
wholesale price and add a margin; PVPC is the regulated indexed reference, with its own formula.

Self-contained on purpose: it does not depend on the market or the API (the protocol depends on it).
Retention is not here: it is the shared `retention.RetentionRule`, set per company in `seed.py`.
"""

from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Protocol

from negotiator.power_advice import PowerRates

CONTRACTED_POWER_KW = 4.6


class PriceKind(StrEnum):
    FIXED = "fixed"
    INDEXED = "indexed"
    PVPC = "pvpc"


class PeriodAmounts(Protocol):
    """Anything with an amount for each 2.0TD energy period (kWh, for example)."""

    peak: float
    flat: float
    valley: float


@dataclass(frozen=True)
class PeriodRates:
    """A value for each 2.0TD energy period."""

    peak: float
    flat: float
    valley: float

    @classmethod
    def same(cls, value: float) -> "PeriodRates":
        return cls(peak=value, flat=value, valley=value)

    def dot(self, kwh: PeriodAmounts) -> float:
        return self.peak * kwh.peak + self.flat * kwh.flat + self.valley * kwh.valley


@dataclass(frozen=True)
class Tariff:
    company_id: str
    company_name: str
    name: str
    kind: PriceKind
    power_eur_per_kw_day: PowerRates
    energy_eur_per_kwh: PeriodRates | None = None  # fixed tariffs only
    indexed_margin_eur_per_kwh: float = 0.0  # indexed tariffs only
    renewable: bool = False  # certified 100 % renewable origin
    permanence_months: int = 0

    def __post_init__(self) -> None:
        if (self.kind is PriceKind.FIXED) != (self.energy_eur_per_kwh is not None):
            raise ValueError("Only fixed tariffs have energy prices")

    @property
    def is_indexed(self) -> bool:
        return self.kind is not PriceKind.FIXED

    @property
    def single_price(self) -> bool:
        """A fixed tariff with the same price at every hour (as opposed to three periods)."""
        energy = self.energy_eur_per_kwh
        return energy is not None and energy.peak == energy.flat == energy.valley

    @property
    def periods(self) -> int:
        """1 for a single price, 3 for a price by period (indexed prices change every hour)."""
        return 1 if self.single_price else 3

    @property
    def full_name(self) -> str:
        return f"{self.company_name} {self.name}"

    def with_energy_discount(self, discount_pct: float, name: str) -> "Tariff":
        """The same fixed tariff with every energy price lowered by `discount_pct` percent. Power is untouched."""
        if self.energy_eur_per_kwh is None:
            raise ValueError("Only fixed tariffs can be discounted")
        factor = 1 - discount_pct / 100
        energy = self.energy_eur_per_kwh
        discounted = PeriodRates(
            peak=round(energy.peak * factor, 4), flat=round(energy.flat * factor, 4), valley=round(energy.valley * factor, 4)
        )
        return replace(self, name=name, energy_eur_per_kwh=discounted)


# The holder today: Mockerdrola, single price, 4.6 kW.
MOCKERDROLA_SINGLE = Tariff(
    company_id="mockerdrola",
    company_name="Mockerdrola",
    name="Tarifa Precio Único",
    kind=PriceKind.FIXED,
    energy_eur_per_kwh=PeriodRates.same(0.165),
    power_eur_per_kw_day=PowerRates(peak=0.098, valley=0.012),
)
MOCKERDROLA_THREE_PERIODS = Tariff(
    company_id="mockerdrola",
    company_name="Mockerdrola",
    name="Tarifa Tres Tramos",
    kind=PriceKind.FIXED,
    energy_eur_per_kwh=PeriodRates(peak=0.222, flat=0.158, valley=0.108),
    power_eur_per_kw_day=PowerRates(peak=0.098, valley=0.012),
)

FALSESA_POWER = PowerRates(peak=0.0925, valley=0.0105)
FALSESA_SINGLE = Tariff(
    company_id="falsesa",
    company_name="Falsesa",
    name="Tarifa Fija",
    kind=PriceKind.FIXED,
    energy_eur_per_kwh=PeriodRates.same(0.152),
    power_eur_per_kw_day=FALSESA_POWER,
)
FALSESA_THREE_PERIODS = Tariff(
    company_id="falsesa",
    company_name="Falsesa",
    name="Tarifa Tres Tramos",
    kind=PriceKind.FIXED,
    energy_eur_per_kwh=PeriodRates(peak=0.212, flat=0.145, valley=0.100),
    power_eur_per_kw_day=FALSESA_POWER,
)
FALSESA_GREEN = Tariff(
    company_id="falsesa",
    company_name="Falsesa",
    name="Tarifa Verde",
    kind=PriceKind.FIXED,
    energy_eur_per_kwh=PeriodRates(peak=0.215, flat=0.150, valley=0.104),
    power_eur_per_kw_day=FALSESA_POWER,
    renewable=True,
)
FALSESA_MARKET = Tariff(
    company_id="falsesa",
    company_name="Falsesa",
    name="Tarifa Mercado",
    kind=PriceKind.INDEXED,
    indexed_margin_eur_per_kwh=0.015,
    power_eur_per_kw_day=FALSESA_POWER,
)

FAKTURGY_POWER = PowerRates(peak=0.076, valley=0.007)
FAKTURGY_SAVER = Tariff(
    company_id="fakturgy",
    company_name="Fakturgy",
    name="Tarifa Ahorro 12",
    kind=PriceKind.FIXED,
    energy_eur_per_kwh=PeriodRates(peak=0.215, flat=0.145, valley=0.098),
    power_eur_per_kw_day=FAKTURGY_POWER,
    permanence_months=12,
)
FAKTURGY_GREEN = Tariff(
    company_id="fakturgy",
    company_name="Fakturgy",
    name="Tarifa Ahorro Verde 12",
    kind=PriceKind.FIXED,
    energy_eur_per_kwh=PeriodRates(peak=0.228, flat=0.158, valley=0.110),
    power_eur_per_kw_day=FAKTURGY_POWER,
    renewable=True,
    permanence_months=12,
)

# Cheap kWh but expensive power: it only pays off for homes that use little power.
REPSMOCK_CHEAP_ENERGY = Tariff(
    company_id="repsmock",
    company_name="Repsmock",
    name="Tarifa Energía Barata 12",
    kind=PriceKind.FIXED,
    energy_eur_per_kwh=PeriodRates.same(0.1335),
    power_eur_per_kw_day=PowerRates(peak=0.108, valley=0.010),
    permanence_months=12,
)

# The regulated reference, sold by a reference retailer: a mix of the day-ahead and forward prices; its margin is in
# the power term.
PVPC = Tariff(
    company_id="reference",
    company_name="Comercializadora de referencia",
    name="PVPC (tarifa regulada)",
    kind=PriceKind.PVPC,
    power_eur_per_kw_day=PowerRates(peak=0.0925, valley=0.0040),
)

# The tariff the holder has today, with the power they have today.
TODAY_TARIFF = MOCKERDROLA_SINGLE

CATALOGUE: tuple[Tariff, ...] = (
    MOCKERDROLA_SINGLE,
    MOCKERDROLA_THREE_PERIODS,
    FALSESA_SINGLE,
    FALSESA_THREE_PERIODS,
    FALSESA_GREEN,
    FALSESA_MARKET,
    FAKTURGY_SAVER,
    FAKTURGY_GREEN,
    REPSMOCK_CHEAP_ENERGY,
    PVPC,
)
