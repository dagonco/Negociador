"""The Spanish household electricity bill: from the energy and power terms to what the holder pays.

Pure and deterministic. Every line is rounded half up to the cent, as an invoice does:

    base       = energy + power
    tax        = base * 5.11269632 %            (impuesto especial sobre la electricidad)
    meter      = 0.81 EUR * months              (alquiler del equipo de medida)
    vat        = (base + tax + meter) * 21 %    (IVA)
    total      = base + tax + meter + vat
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

ELECTRICITY_TAX_RATE = Decimal("0.0511269632")
METER_RENTAL_EUR_PER_MONTH = Decimal("0.81")
VAT_RATE = Decimal("0.21")

MONTHS_PER_YEAR = 12


def _cents(amount: Decimal) -> Decimal:
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _money(amount: float | Decimal) -> Decimal:
    return _cents(Decimal(str(amount)))


@dataclass(frozen=True)
class Bill:
    """The bill for `months` months. Amounts in euros."""

    months: int
    energy_eur: float
    power_eur: float
    electricity_tax_eur: float
    meter_rental_eur: float
    vat_eur: float
    total_eur: float

    @property
    def monthly_estimate_eur(self) -> float:
        """The average monthly invoice, to the cent."""
        return float(_cents(Decimal(str(self.total_eur)) / self.months))

    @property
    def annual_total_eur(self) -> float:
        """The total scaled to twelve months (the same as `total_eur` for a yearly bill)."""
        return float(_cents(Decimal(str(self.total_eur)) * MONTHS_PER_YEAR / self.months))


def household_bill(energy_eur: float, power_eur: float, months: int = MONTHS_PER_YEAR) -> Bill:
    """The bill for `months` months whose energy and power terms (before taxes) are the given amounts."""
    if months <= 0:
        raise ValueError("A bill covers at least one month")
    energy = _money(energy_eur)
    power = _money(power_eur)
    tax = _cents((energy + power) * ELECTRICITY_TAX_RATE)
    meter = _cents(METER_RENTAL_EUR_PER_MONTH * months)
    taxable = energy + power + tax + meter
    vat = _cents(taxable * VAT_RATE)
    return Bill(
        months=months,
        energy_eur=float(energy),
        power_eur=float(power),
        electricity_tax_eur=float(tax),
        meter_rental_eur=float(meter),
        vat_eur=float(vat),
        total_eur=float(taxable + vat),
    )


def with_taxes(amount_eur: float) -> float:
    """An amount of energy or power with the electricity tax and VAT on top (no meter rental)."""
    taxed = _money(amount_eur) * (1 + ELECTRICITY_TAX_RATE) * (1 + VAT_RATE)
    return float(_cents(taxed))
