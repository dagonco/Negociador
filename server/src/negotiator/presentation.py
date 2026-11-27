"""Contracts, offers and prices as the app and the agent read them. Strings are ready to display,
in Spanish. Shared by the app API and the MCP tools."""

from negotiator import spanish
from negotiator.electricity_catalog import PriceKind, Tariff
from negotiator.gas_catalog import GasTariff
from negotiator.gas_pricing import gas_year
from negotiator.packs import Combination, CombinationKind
from negotiator.protocol import (
    Contract,
    ElectricityPlan,
    GasPlan,
    Offer,
    OfferKind,
    PackRef,
    Plan,
    Quote,
    SchedulePeriod,
    TelecomPlan,
)

KIND_LABELS = {
    OfferKind.CATALOG: "Precio público",
    OfferKind.ACQUISITION: "Captación por portabilidad",
    OfferKind.RETENTION: "Retención de tu compañía",
    OfferKind.PACK: "Pack luz y gas",
}


def highlights(plan: Plan) -> list[dict]:
    if isinstance(plan, TelecomPlan):
        return [
            {"label": "Fibra", "value": spanish.fiber_label(plan.fiber_mbps)},
            {"label": "Móvil", "value": spanish.lines_label(plan.mobile_lines, plan.mobile_data)},
            {"label": "TV", "value": spanish.TV_LABELS[plan.tv]},
        ]
    if isinstance(plan, GasPlan):
        return [
            {"label": "Precio", "value": _gas_price_type(plan.tariff)},
            {"label": "Término fijo", "value": f"{spanish.decimal(plan.tariff.fixed_eur_per_month)} €/mes"},
            {"label": "Consumo", "value": _gas_consumption()},
        ]
    assert isinstance(plan, ElectricityPlan)
    return [
        {"label": "Precio", "value": _price_type(plan.tariff)},
        {"label": "Potencia", "value": _power(plan)},
        {"label": "Origen", "value": "Renovable" if plan.tariff.renewable else "No renovable"},
    ]


def _rate(eur_per_kwh: float) -> str:
    """Three decimals, or four when the price needs them: 0,150 and 0,1335."""
    return spanish.decimal(eur_per_kwh, 3 if round(eur_per_kwh, 3) == eur_per_kwh else 4)


def _price_type(tariff: Tariff) -> str:
    match tariff.kind:
        case PriceKind.PVPC:
            return "PVPC (regulado)"
        case PriceKind.INDEXED:
            return f"Indexado (mercado + {_rate(tariff.indexed_margin_eur_per_kwh)} €/kWh)"
    energy = tariff.energy_eur_per_kwh
    assert energy is not None
    if tariff.single_price:
        return f"Fijo {_rate(energy.peak)} €/kWh"
    prices = " / ".join(_rate(price) for price in (energy.peak, energy.flat, energy.valley))
    return f"Tres tramos {prices} €/kWh"


def _gas_price_type(tariff: GasTariff) -> str:
    if tariff.variable_eur_per_kwh is None:
        return "TUR (regulada, se revisa cada trimestre)"
    return f"Fijo {_rate(tariff.variable_eur_per_kwh)} €/kWh"


def _gas_consumption() -> str:
    year = gas_year()
    return f"{spanish.decimal(year.annual_kwh, 0)} kWh al año, {year.heating_share_percent} % calefacción"


def _power(plan: ElectricityPlan) -> str:
    text = f"{spanish.number(plan.power_kw)} kW"
    if plan.changes_power_from_kw is not None:
        text += f" (hoy {spanish.number(plan.changes_power_from_kw)} kW)"
    return text


def schedule_view(schedule: list[SchedulePeriod]) -> list[dict]:
    return [period.model_dump() for period in schedule]


def price_text(priced: Quote | Contract) -> str:
    """"68 € al mes los 12 primeros meses, luego 85 € al mes": the price the holder reads."""
    if priced.monthly_is_estimate:
        return f"unos {spanish.euros(round(priced.monthly_schedule[0].monthly_eur))} al mes"
    first, *rest = priced.monthly_schedule
    if not rest:
        return f"{spanish.euros(first.monthly_eur)} al mes"
    then = ", luego ".join(f"{spanish.euros(period.monthly_eur)} al mes" for period in rest)
    return f"{spanish.euros(first.monthly_eur)} al mes los {first.to_month} primeros meses, luego {then}"


def energy_price_text(electricity_eur: float, gas_eur: float) -> str:
    """"unos 160 € al mes (luz unos 94 €, gas unos 65 €)": two bills, each an estimate."""
    total, luz, gas = (spanish.euros(round(eur)) for eur in (electricity_eur + gas_eur, electricity_eur, gas_eur))
    return f"unos {total} al mes (luz unos {luz}, gas unos {gas})"


def combination_price_text(combination: Combination) -> str:
    return energy_price_text(combination.electricity.highest_monthly_eur, combination.gas.highest_monthly_eur)


def pack_note(pack: PackRef, company_name: str) -> str:
    """"Pack Dúo: luz y gas con Falsesa"."""
    return f"{pack.name}: luz y gas con {company_name}"


def permanence_note(months_left: int) -> str | None:
    if months_left == 0:
        return None
    return "Te queda 1 mes de permanencia" if months_left == 1 else f"Te quedan {months_left} meses de permanencia"


def contract_view(contract: Contract, company_name: str) -> dict:
    return {
        "kind": contract.plan.kind,
        "company": company_name,
        "plan": contract.plan.name,
        "highlights": highlights(contract.plan),
        "monthly_eur": contract.monthly_eur,
        "monthly_schedule": schedule_view(contract.monthly_schedule),
        "monthly_is_estimate": contract.monthly_is_estimate,
        "permanence_note": permanence_note(contract.permanence_left_months),
        "pack_note": pack_note(contract.pack, company_name) if contract.pack else None,
    }


def offer_view(offer: Offer) -> dict:
    pack_highlight = [{"label": "Pack", "value": pack_note(offer.pack, offer.company_name)}] if offer.pack else []
    return {
        "id": offer.id,
        "service": offer.service,
        "company": offer.company_name,
        "kind": offer.kind,
        "kind_label": KIND_LABELS[offer.kind],
        "plan": offer.plan.name,
        "pack": offer.pack.model_dump() if offer.pack else None,
        "highlights": highlights(offer.plan) + pack_highlight,
        "monthly_schedule": schedule_view(offer.monthly_schedule),
        "monthly_is_estimate": offer.monthly_is_estimate,
        "permanence_months": offer.permanence_months,
        "one_off_eur": offer.one_off_eur,
        "one_off_note": offer.one_off_note,
        "total_12m_eur": offer.total_12m_eur,
        "signature": offer.signature,
        "valid_until": offer.valid_until.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
