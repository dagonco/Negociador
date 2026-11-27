package com.equinox.negotiator.data

/** Payloads as the server sends them. */
object Fixtures {
    const val TELECOM_WISHES =
        """{"fiber_mbps": 1000, "mobile_lines": 2, "mobile_data": "unlimited", "tv": "none", "max_permanence_months": 24, "max_monthly_eur": null}"""

    const val ELECTRICITY_WISHES =
        """{"renewable_only": false, "accept_indexed": false, "max_permanence_months": 24, "adjust_power": true}"""

    const val GAS_WISHES = """{"accept_indexed": false, "max_permanence_months": 24}"""

    const val ENERGY = """
        {"wishes": $ELECTRICITY_WISHES, "summary": "Luz y gas · precio fijo · potencia ajustable", "together_by_default": false}"""

    const val TELECOM_SERVICE = """
        {"kind": "telecom", "company": "Mockvistar", "plan": "Fusión 2 líneas",
         "highlights": [{"label": "Fibra", "value": "1 Gb"}, {"label": "Móvil", "value": "2 líneas ilimitadas"}, {"label": "TV", "value": "Sin TV"}],
         "monthly_eur": 68.00, "monthly_schedule": [{"from_month": 1, "to_month": null, "monthly_eur": 68.00}],
         "monthly_is_estimate": false,
         "permanence_note": "Te quedan 6 meses de permanencia", "pack_note": null,
         "wishes": $TELECOM_WISHES}"""

    /** After contracting a promotion: the schedule says what stays after it. */
    const val CONTRACTED_TELECOM_SERVICE = """
        {"kind": "telecom", "company": "Mockafone", "plan": "One Familia",
         "highlights": [{"label": "Fibra", "value": "1 Gb"}],
         "monthly_eur": 68.00,
         "monthly_schedule": [{"from_month": 1, "to_month": 12, "monthly_eur": 68.00}, {"from_month": 13, "to_month": null, "monthly_eur": 85.00}],
         "monthly_is_estimate": false, "permanence_note": "12 meses de permanencia",
         "pack_note": null, "wishes": $TELECOM_WISHES}"""

    const val ELECTRICITY_SERVICE = """
        {"kind": "electricity", "company": "Mockerdrola", "plan": "Tarifa Precio Único",
         "highlights": [{"label": "Energía", "value": "0,165 €/kWh"}, {"label": "Potencia", "value": "4,6 kW"}],
         "monthly_eur": 103.56, "monthly_schedule": [{"from_month": 1, "to_month": null, "monthly_eur": 103.56}],
         "monthly_is_estimate": true, "permanence_note": null, "pack_note": null,
         "wishes": $ELECTRICITY_WISHES}"""

    const val GAS_SERVICE = """
        {"kind": "gas", "company": "Mockerdrola", "plan": "Gas Tarifa Fija",
         "highlights": [{"label": "Precio", "value": "Fijo 0,0635 €/kWh"}, {"label": "Término fijo", "value": "9,20 €/mes"}, {"label": "Consumo", "value": "8.052 kWh al año, 63 % calefacción"}],
         "monthly_eur": 65.29, "monthly_schedule": [{"from_month": 1, "to_month": null, "monthly_eur": 65.29}],
         "monthly_is_estimate": true, "permanence_note": null, "pack_note": null,
         "wishes": $GAS_WISHES}"""

    /** After contracting a pack, both energy cards say so. */
    const val PACK_GAS_SERVICE = """
        {"kind": "gas", "company": "Falsesa", "plan": "Gas Fijo", "highlights": [],
         "monthly_eur": 61.60, "monthly_schedule": [{"from_month": 1, "to_month": null, "monthly_eur": 61.60}],
         "monthly_is_estimate": true, "permanence_note": null, "pack_note": "Pack Dúo: luz y gas con Falsesa",
         "wishes": $GAS_WISHES}"""

    const val SERVICES_RESPONSE =
        """{"holder": "David", "services": [$ELECTRICITY_SERVICE, $GAS_SERVICE, $TELECOM_SERVICE], "energy": $ENERGY}"""

    const val OFFER = """
        {"id": "o-3", "service": "telecom", "pack": null, "company": "Mockafone", "kind": "acquisition", "kind_label": "Captación por portabilidad",
         "plan": "One Familia",
         "highlights": [{"label": "Fibra", "value": "1 Gb"}, {"label": "Móvil", "value": "3 líneas ilimitadas"}, {"label": "TV", "value": "Series y cine"}],
         "monthly_schedule": [{"from_month": 1, "to_month": 12, "monthly_eur": 68.00}, {"from_month": 13, "to_month": null, "monthly_eur": 85.00}],
         "monthly_is_estimate": false, "permanence_months": 12,
         "one_off_eur": 60.00, "one_off_note": "60 € por dejar tu permanencia actual",
         "total_12m_eur": 876.00, "signature": "signed-by:mockafone:o-3", "valid_until": "2026-11-28T10:00:00Z"}"""

    /** An offer without one-off costs: `one_off_note` may be null. */
    const val PUBLIC_OFFER = """
        {"id": "o-9", "service": "telecom", "pack": null, "company": "Digimock", "kind": "catalog", "kind_label": "Precio público", "plan": "Digi Mini",
         "highlights": [], "monthly_schedule": [{"from_month": 1, "to_month": null, "monthly_eur": 27.00}],
         "monthly_is_estimate": false, "permanence_months": 0, "one_off_eur": 0, "one_off_note": null,
         "total_12m_eur": 324.00, "signature": "signed-by:digimock:o-9", "valid_until": "2026-11-28T10:00:00Z"}"""

    /** One of the two offers of Falsesa's Pack Dúo: its `kind` is `pack` and it carries the pack. */
    const val PACK_OFFER = """
        {"id": "o-21", "service": "gas", "pack": {"id": "k-3", "name": "Pack Dúo"},
         "company": "Falsesa", "kind": "pack", "kind_label": "Pack luz y gas", "plan": "Gas Fijo",
         "highlights": [{"label": "Precio", "value": "Fijo 0,0540 €/kWh"}, {"label": "Término fijo", "value": "8,50 €/mes"},
                        {"label": "Pack", "value": "Pack Dúo: luz y gas con Falsesa"}],
         "monthly_schedule": [{"from_month": 1, "to_month": null, "monthly_eur": 56.73}],
         "monthly_is_estimate": true, "permanence_months": 0, "one_off_eur": 0, "one_off_note": null,
         "total_12m_eur": 680.76, "signature": "signed-by:falsesa:o-21", "valid_until": "2026-11-28T10:00:00Z"}"""

    const val ELECTRICITY_OFFER = """
        {"id": "o-12", "service": "electricity", "pack": null, "company": "Repsmock", "kind": "catalog",
         "kind_label": "Precio público", "plan": "Tarifa Energía Barata 12",
         "highlights": [{"label": "Precio", "value": "Fijo 0,1335 €/kWh"}, {"label": "Potencia", "value": "3,45 kW (hoy 4,6 kW)"}, {"label": "Origen", "value": "No renovable"}],
         "monthly_schedule": [{"from_month": 1, "to_month": null, "monthly_eur": 83.89}],
         "monthly_is_estimate": true, "permanence_months": 12, "one_off_eur": 0, "one_off_note": null,
         "total_12m_eur": 1006.64, "signature": "signed-by:repsmock:o-12", "valid_until": "2026-11-28T10:00:00Z"}"""

    const val GAS_OFFER = """
        {"id": "o-17", "service": "gas", "pack": null, "company": "Fakenosa", "kind": "catalog",
         "kind_label": "Precio público", "plan": "Gas Precio Fijo 12",
         "highlights": [{"label": "Precio", "value": "Fijo 0,0530 €/kWh"}, {"label": "Término fijo", "value": "6,90 €/mes"}, {"label": "Consumo", "value": "8.052 kWh al año, 63 % calefacción"}],
         "monthly_schedule": [{"from_month": 1, "to_month": null, "monthly_eur": 53.98}],
         "monthly_is_estimate": true, "permanence_months": 12, "one_off_eur": 0, "one_off_note": null,
         "total_12m_eur": 647.75, "signature": "signed-by:fakenosa:o-17", "valid_until": "2026-11-28T10:00:00Z"}"""

    private const val SEALS = """
        [{"kind": "identity", "title": "Eres tú", "detail": "La red confirma que autorizas desde la SIM del titular."},
         {"kind": "authentic_offer", "title": "Oferta auténtica", "detail": "Firmada por Mockafone y firme durante 24 horas."},
         {"kind": "within_limits", "title": "Tu agente no se sale", "detail": "Respeta tus límites y nada se contrata sin tu toque."}]"""

    /** A single service: one change, and the combined figures are those of the change. */
    const val PROPOSAL = """
        {"id": "p-7", "service": "telecom", "wishes_summary": "1 Gb · 3 líneas ilimitadas · TV con series",
         "kind": "single", "title": "Mockafone, One Familia",
         "changes": [{"service": "telecom",
           "before": {"kind": "telecom", "company": "Mockvistar", "plan": "Fusión 2 líneas", "highlights": [],
                      "monthly_eur": 68.00, "monthly_is_estimate": false, "permanence_note": "Te quedan 6 meses de permanencia"},
           "after": $OFFER,
           "difference_12m_eur": 60.00}],
         "before_monthly_eur": 68.00, "after_monthly_eur": 68.00, "monthly_is_estimate": false,
         "before_total_12m_eur": 816.00, "after_total_12m_eur": 876.00, "difference_12m_eur": 60.00,
         "contrast": null,
         "why": "Tienes la tercera línea y las series por los mismos 68 € al mes el primer año y 85 € después; Mockvistar no ha podido igualarlo.",
         "negotiation_note": "La mejor de 4 ofertas firmes. Mockvistar ha intentado retenerte, pero no llega.",
         "seals": $SEALS}"""

    /** Energy, two changes: electricity with Repsmock and gas with Fakenosa. */
    const val ENERGY_PROPOSAL = """
        {"id": "p-40", "service": "energy", "wishes_summary": "Luz y gas · precio fijo · potencia ajustable",
         "kind": "split", "title": "Luz con Repsmock y gas con Fakenosa",
         "changes": [
           {"service": "electricity",
            "before": {"kind": "electricity", "company": "Mockerdrola", "plan": "Tarifa Precio Único", "highlights": [],
                       "monthly_eur": 103.56, "monthly_is_estimate": true, "permanence_note": null, "pack_note": null},
            "after": $ELECTRICITY_OFFER, "difference_12m_eur": -236.07},
           {"service": "gas",
            "before": {"kind": "gas", "company": "Mockerdrola", "plan": "Gas Tarifa Fija", "highlights": [],
                       "monthly_eur": 65.29, "monthly_is_estimate": true, "permanence_note": null, "pack_note": null},
            "after": $GAS_OFFER, "difference_12m_eur": -135.70}],
         "before_monthly_eur": 168.85, "after_monthly_eur": 137.87, "monthly_is_estimate": true,
         "before_total_12m_eur": 2026.16, "after_total_12m_eur": 1654.39, "difference_12m_eur": -371.77,
         "contrast": "Por separado ahorras 23,57 € al año frente al mejor pack (Pack Dúo de Falsesa).",
         "why": "Pagas unos 138 € al mes entre luz y gas, con la potencia bajada a 3,45 kW y 12 meses de permanencia en los dos. Por separado sale mejor que cualquier pack, y Mockerdrola no ha podido igualarlo.",
         "negotiation_note": "La mejor de 4 combinaciones de luz y gas. Mockerdrola ha intentado retenerte, pero no llega.",
         "seals": $SEALS}"""

    /** What the holder has is the best for what they ask: no changes, today's totals, no seals. */
    const val KEEP_PROPOSAL = """
        {"id": "p-41", "service": "energy", "wishes_summary": "Luz y gas · precio fijo · sin permanencia",
         "kind": "keep", "title": "Lo que ya tienes es lo mejor para lo que pides", "changes": [],
         "before_monthly_eur": 168.85, "after_monthly_eur": 168.85, "monthly_is_estimate": true,
         "before_total_12m_eur": 2026.16, "after_total_12m_eur": 2026.16, "difference_12m_eur": 0.0,
         "contrast": "Ningún pack ni combinación por separado mejora lo que pagas hoy.",
         "why": "Con tus límites ninguna oferta firme sale más barata el primer año.",
         "negotiation_note": "He comparado 4 combinaciones de luz y gas.",
         "seals": []}"""

    const val WISHES_EVENT =
        """{"type": "wishes", "wishes": {"fiber_mbps": 1000, "mobile_lines": 3, "mobile_data": "unlimited", "tv": "football", "max_permanence_months": 24, "max_monthly_eur": null}, "summary": "1 Gb · 3 líneas ilimitadas · TV con fútbol"}"""
    const val TELECOM_WISHES_WITH_SERVICE =
        """{"type": "wishes", "service": "telecom", "wishes": {"fiber_mbps": 1000, "mobile_lines": 3, "mobile_data": "unlimited", "tv": "football", "max_permanence_months": 24, "max_monthly_eur": null}, "summary": "1 Gb · 3 líneas ilimitadas · TV con fútbol"}"""
    const val GAS_WISHES_EVENT =
        """{"type": "wishes", "service": "gas", "wishes": {"accept_indexed": false, "max_permanence_months": 0}, "summary": "Gas · precio fijo · sin permanencia"}"""
    const val ENERGY_WISHES_EVENT =
        """{"type": "wishes", "service": "energy", "wishes": {"renewable_only": true, "accept_indexed": false, "max_permanence_months": 0, "adjust_power": false}, "summary": "Luz y gas · renovable · sin permanencia"}"""
    const val UNCLEAR_EVENT =
        """{"type": "unclear", "message": "No sé qué servicio quieres negociar. Dime uno cada vez, por ejemplo «bájame la luz»."}"""
    const val STEP_EVENT = """{"type": "step", "text": "Pido oferta a las cinco operadoras."}"""
    const val PROPOSAL_EVENT = """{"type": "proposal", "proposal": $PROPOSAL}"""
    const val ENERGY_PROPOSAL_EVENT = """{"type": "proposal", "proposal": $ENERGY_PROPOSAL}"""
    const val KEEP_PROPOSAL_EVENT = """{"type": "proposal", "proposal": $KEEP_PROPOSAL}"""
    const val ERROR_EVENT = """{"type": "error", "message": "El agente no ha podido terminar. Vuelve a intentarlo."}"""
}
