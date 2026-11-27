"""The Spanish household natural gas bill: from the fixed and variable terms to what the holder pays.

Pure and deterministic. Every line is rounded half up to the cent, as an invoice does:

    base       = fixed + variable
    tax        = kWh * 0.00234 EUR              (impuesto especial sobre hidrocarburos, 0.65 EUR/GJ)
    meter      = 0.58 EUR * months              (alquiler del contador, G4 up to 6 m3/h)
    vat        = (base + tax + meter) * 21 %    (IVA)
    total      = base + tax + meter + vat
"""

from dataclasses import dataclass
from decimal import Decimal

from negotiator.electricity_bill import MONTHS_PER_YEAR, VAT_RATE
from negotiator.pricing import cents

HYDROCARBON_TAX_EUR_PER_KWH = Decimal("0.00234")
METER_RENTAL_EUR_PER_MONTH = Decimal("0.58")


@dataclass(frozen=True)
class GasBill:
    """The bill for `months` months. Amounts in euros."""

    months: int
    fixed_eur: float
    variable_eur: float
    hydrocarbon_tax_eur: float
    meter_rental_eur: float
    vat_eur: float
    total_eur: float

    @property
    def monthly_estimate_eur(self) -> float:
        """The average monthly invoice, to the cent."""
        return float(cents(Decimal(str(self.total_eur)) / self.months))


def household_gas_bill(fixed_eur: float, variable_eur: float, kwh: float, months: int = MONTHS_PER_YEAR) -> GasBill:
    """The bill for `months` months whose fixed and variable terms (before taxes) are the given amounts, for `kwh`."""
    if months <= 0:
        raise ValueError("A bill covers at least one month")
    fixed = cents(fixed_eur)
    variable = cents(variable_eur)
    tax = cents(Decimal(str(kwh)) * HYDROCARBON_TAX_EUR_PER_KWH)
    meter = cents(METER_RENTAL_EUR_PER_MONTH * months)
    taxable = fixed + variable + tax + meter
    vat = cents(taxable * VAT_RATE)
    return GasBill(
        months=months,
        fixed_eur=float(fixed),
        variable_eur=float(variable),
        hydrocarbon_tax_eur=float(tax),
        meter_rental_eur=float(meter),
        vat_eur=float(vat),
        total_eur=float(taxable + vat),
    )
