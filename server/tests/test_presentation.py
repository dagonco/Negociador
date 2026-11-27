from negotiator import seed, spanish
from negotiator.presentation import energy_price_text, highlights, offer_view, permanence_note, price_text
from negotiator.protocol import NegotiationKind, SchedulePeriod, ServiceKind
from negotiator.wishes import ElectricityWishes, EnergyWishes, TelecomWishes


def test_spanish_money_and_numbers():
    assert spanish.euros(60) == "60 €"
    assert spanish.euros(59.5) == "59,50 €"
    assert spanish.euros(1794) == "1.794 €"
    assert spanish.decimal(1994.12) == "1.994,12"
    assert spanish.number(12.5) == "12,5"
    assert spanish.number(22.0) == "22"


def test_prices_read_month_by_month():
    market = seed.build_market()

    assert price_text(market.contract(ServiceKind.TELECOM)) == "68 € al mes"
    assert price_text(market.contract(ServiceKind.ELECTRICITY)) == "unos 104 € al mes"


def test_a_promotion_reads_with_both_prices():
    class Priced:
        monthly_is_estimate = False
        monthly_schedule = [SchedulePeriod(from_month=1, to_month=12, monthly_eur=68), SchedulePeriod(from_month=13, to_month=None, monthly_eur=85)]

    assert price_text(Priced()) == "68 € al mes los 12 primeros meses, luego 85 € al mes"


def test_permanence_note():
    assert permanence_note(0) is None
    assert permanence_note(1) == "Te queda 1 mes de permanencia"
    assert permanence_note(6) == "Te quedan 6 meses de permanencia"


def test_an_offer_view_has_exactly_the_fields_of_the_contract():
    market = seed.build_market()
    offer = market.request_offers(ServiceKind.TELECOM, TelecomWishes(mobile_lines=3)).offers[0]

    assert set(offer_view(offer)) == {
        "id", "service", "company", "kind", "kind_label", "plan", "pack", "highlights", "monthly_schedule", "monthly_is_estimate",
        "permanence_months", "one_off_eur", "one_off_note", "total_12m_eur", "signature", "valid_until",
    }


def test_electricity_highlights_say_the_price_type_the_power_and_the_origin():
    market = seed.build_market()
    offers = {
        (o.company_id, o.plan.name): o
        for o in market.request_offers(ServiceKind.ELECTRICITY, ElectricityWishes(accept_indexed=True)).offers
    }

    def values(company, plan):
        return [h["value"] for h in highlights(offers[(company, plan)].plan)]

    assert values("repsmock", "Tarifa Energía Barata 12") == ["Fijo 0,1335 €/kWh", "3,45 kW (hoy 4,6 kW)", "No renovable"]
    assert values("falsesa", "Tarifa Verde") == ["Tres tramos 0,215 / 0,150 / 0,104 €/kWh", "3,45 kW (hoy 4,6 kW)", "Renovable"]
    assert values("falsesa", "Tarifa Mercado")[0] == "Indexado (mercado + 0,015 €/kWh)"
    assert values("reference", "PVPC (tarifa regulada)")[0] == "PVPC (regulado)"


def test_the_power_is_not_compared_with_today_when_it_is_kept():
    market = seed.build_market()
    [offer, *_] = market.request_offers(ServiceKind.ELECTRICITY, ElectricityWishes(adjust_power=False)).offers

    assert {"label": "Potencia", "value": "4,6 kW"} in highlights(offer.plan)


def test_an_energy_price_reads_both_bills_as_estimates():
    assert energy_price_text(103.56, 65.29) == "unos 169 € al mes (luz unos 104 €, gas unos 65 €)"


def test_a_pack_offer_names_its_pack_and_the_company_in_a_highlight_and_a_single_offer_has_none():
    market = seed.build_market()
    offers = market.request_offers(NegotiationKind.ENERGY, EnergyWishes()).offers
    pack_offer = next(o for o in offers if o.pack is not None and o.pack.name == "Pack Dúo")
    single = next(o for o in offers if o.pack is None)

    view = offer_view(pack_offer)

    assert view["service"] in ("electricity", "gas")
    assert view["pack"] == {"id": pack_offer.pack.id, "name": "Pack Dúo"}
    assert view["highlights"][-1] == {"label": "Pack", "value": "Pack Dúo: luz y gas con Falsesa"}
    assert offer_view(single)["pack"] is None
    assert "Pack" not in [h["label"] for h in offer_view(single)["highlights"]]
