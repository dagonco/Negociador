package com.equinox.negotiator.ui.preview

import com.equinox.negotiator.domain.Ask
import com.equinox.negotiator.domain.Change
import com.equinox.negotiator.domain.ElectricityWishes
import com.equinox.negotiator.domain.Energy
import com.equinox.negotiator.domain.GasWishes
import com.equinox.negotiator.domain.Highlight
import com.equinox.negotiator.domain.HomeState
import com.equinox.negotiator.domain.MobileData
import com.equinox.negotiator.domain.Offer
import com.equinox.negotiator.domain.Pack
import com.equinox.negotiator.domain.Portfolio
import com.equinox.negotiator.domain.PricePeriod
import com.equinox.negotiator.domain.Proposal
import com.equinox.negotiator.domain.ProposalKind
import com.equinox.negotiator.domain.Seal
import com.equinox.negotiator.domain.Service
import com.equinox.negotiator.domain.ServiceKind
import com.equinox.negotiator.domain.TelecomWishes
import com.equinox.negotiator.domain.TvPackage
import kotlin.math.roundToLong

/**
 * Sample data for previews and tests of the UI; mirrors what the real server sends.
 * The telecom proposal is the market's telecom scenario A; the energy proposals are the luz y gas rows A (split) and
 * D (pack). The holder has electricity and gas with Mockerdrola and
 * telecom with Mockvistar.
 */
object SampleData {
    val electricityWishes = ElectricityWishes(renewableOnly = false, acceptIndexed = false, maxPermanenceMonths = 24, adjustPower = true)

    val electricity = Service(
        kind = ServiceKind.Electricity,
        company = "Mockerdrola",
        plan = "Tarifa Precio Único",
        highlights = listOf(
            Highlight("Energía", "0,165 €/kWh"),
            Highlight("Potencia", "4,6 kW"),
            Highlight("Permanencia", "Sin permanencia"),
        ),
        monthlyEur = 103.56,
        monthlySchedule = listOf(PricePeriod(1, null, 103.56)),
        monthlyIsEstimate = true,
        permanenceNote = null,
        wishes = electricityWishes,
    )

    val gasWishes = GasWishes(acceptIndexed = false, maxPermanenceMonths = 24)

    val gas = Service(
        kind = ServiceKind.Gas,
        company = "Mockerdrola",
        plan = "Gas Tarifa Fija",
        highlights = listOf(
            Highlight("Precio", "Fijo 0,0635 €/kWh"),
            Highlight("Término fijo", "9,20 €/mes"),
            Highlight("Consumo", "8.052 kWh al año, 63 % calefacción"),
        ),
        monthlyEur = 65.29,
        monthlySchedule = listOf(PricePeriod(1, null, 65.29)),
        monthlyIsEstimate = true,
        permanenceNote = null,
        wishes = gasWishes,
    )

    /** Electricity and gas together: the electricity wishes, applied to both supplies. */
    val energyWishes = electricityWishes.copy(withGas = true)

    val energy = Energy(energyWishes, "Luz y gas · precio fijo · potencia ajustable", togetherByDefault = false)

    val telecomWishes = TelecomWishes(
        fiberMbps = 1000,
        mobileLines = 2,
        mobileData = MobileData.Unlimited,
        tv = TvPackage.None,
        maxPermanenceMonths = 24,
        maxMonthlyEur = null,
    )

    val telecom = Service(
        kind = ServiceKind.Telecom,
        company = "Mockvistar",
        plan = "Fusión 2 líneas",
        highlights = listOf(
            Highlight("Fibra", "1 Gb"),
            Highlight("Móvil", "2 líneas ilimitadas"),
            Highlight("TV", "Sin TV"),
        ),
        monthlyEur = 68.0,
        monthlySchedule = listOf(PricePeriod(1, null, 68.0)),
        monthlyIsEstimate = false,
        permanenceNote = "Te quedan 6 meses de permanencia",
        wishes = telecomWishes,
    )

    val services = listOf(electricity, gas, telecom)

    val portfolio = Portfolio(services, energy)

    /** What the holder asks in scenario A: a third line and series. */
    val scenarioAWishes = telecomWishes.copy(mobileLines = 3, tv = TvPackage.Series)

    /** What led to each proposal: the telecom form of scenario A, the electricity form, and electricity and gas together. */
    val telecomAsk = Ask.Form(HomeState.Requesting(portfolio, telecom, scenarioAWishes))
    val electricityAsk = Ask.Form(HomeState.Requesting(portfolio, electricity, electricityWishes))
    val energyAsk = Ask.Form(HomeState.Requesting(portfolio, gas, energyWishes))

    /** A sentence sent from home, before the agent has said which service it chose. */
    const val textSentence = "Quiero una tarifa de luz sin permanencia"
    val textAsk = Ask.Text(portfolio, textSentence)

    /** What the agent answers when it cannot tell the service, and the sentence that led to it. */
    const val unclearMessage = "No sé qué servicio quieres negociar. Dime uno cada vez, por ejemplo «bájame la luz»."
    const val unclearSentence = "Quiero ahorrar en mis facturas"

    val steps = listOf(
        "Pido oferta a las cinco operadoras.",
        "Dos no tienen lo que pides; me quedo con tres ofertas firmes.",
        "Tu compañía actual intenta retenerte. Comparo de nuevo.",
    )

    /** 68,00 €/mes the first 12 months, then 85,00 €/mes. */
    private val promotionSchedule = listOf(PricePeriod(1, 12, 68.0), PricePeriod(13, null, 85.0))

    val mockafoneOffer = Offer(
        id = "o-3",
        service = ServiceKind.Telecom,
        company = "Mockafone",
        kindLabel = "Captación por portabilidad",
        plan = "One Familia",
        highlights = listOf(
            Highlight("Fibra", "1 Gb"),
            Highlight("Móvil", "3 líneas ilimitadas"),
            Highlight("TV", "Series y cine"),
        ),
        monthlySchedule = promotionSchedule,
        monthlyIsEstimate = false,
        permanenceMonths = 12,
        oneOffEur = 60.0,
        oneOffNote = "60 € por dejar tu permanencia actual",
        total12mEur = 876.0,
        validUntil = "2026-11-28T10:00:00Z",
    )

    private val seals = listOf(
        Seal("identity", "Eres tú", "La red confirma que autorizas desde la SIM del titular."),
        Seal("authentic_offer", "Oferta auténtica", "Firmada por Mockafone y firme durante 24 horas."),
        Seal("within_limits", "Tu agente no se sale", "Respeta tus límites y nada se contrata sin tu toque."),
    )

    private fun sealsSignedBy(detail: String) = seals.map { if (it.kind == "authentic_offer") it.copy(detail = detail) else it }

    /** The `before` of a change: the contract without highlights or wishes, as a proposal sends it. */
    private fun Service.asBefore() = copy(highlights = emptyList(), wishes = null)

    /** A proposal of one change: the combined figures are those of the change. */
    private fun singleProposal(
        id: String,
        wishesSummary: String,
        before: Service,
        after: Offer,
        before12mEur: Double,
        why: String,
        negotiationNote: String,
        seals: List<Seal>,
    ): Proposal {
        val difference = ((after.total12mEur - before12mEur) * 100).roundToLong() / 100.0
        return Proposal(
            id = id,
            service = before.kind,
            wishesSummary = wishesSummary,
            kind = ProposalKind.Single,
            title = "${after.company}, ${after.plan}",
            changes = listOf(Change(before.kind, before.asBefore(), after, difference)),
            beforeMonthlyEur = before.monthlyEur,
            afterMonthlyEur = after.monthlySchedule.first().monthlyEur,
            monthlyIsEstimate = after.monthlyIsEstimate,
            beforeTotal12mEur = before12mEur,
            afterTotal12mEur = after.total12mEur,
            difference12mEur = difference,
            contrast = null,
            why = why,
            negotiationNote = negotiationNote,
            seals = seals,
        )
    }

    /** Telecom, scenario A: Mockafone wins by acquisition; 876 € the first year against 816 € today, 60 € more. */
    val proposal = singleProposal(
        id = "p-7",
        wishesSummary = "1 Gb · 3 líneas ilimitadas · TV con series",
        before = telecom,
        after = mockafoneOffer,
        before12mEur = 816.0,
        why = "Tienes la tercera línea y las series por los mismos 68 € al mes el primer año y 85 € después; Mockvistar no ha podido igualarlo.",
        negotiationNote = "La mejor de 4 ofertas firmes. Mockvistar ha intentado retenerte, pero no llega.",
        seals = seals,
    )

    private val repsmockOffer = Offer(
        id = "o-12",
        service = ServiceKind.Electricity,
        company = "Repsmock",
        kindLabel = "Precio público",
        plan = "Tarifa Energía Barata 12",
        highlights = listOf(
            Highlight("Precio", "Fijo 0,1335 €/kWh"),
            Highlight("Potencia", "3,45 kW (hoy 4,6 kW)"),
            Highlight("Origen", "No renovable"),
        ),
        monthlySchedule = listOf(PricePeriod(1, null, 83.89)),
        monthlyIsEstimate = true,
        permanenceMonths = 12,
        oneOffEur = 0.0,
        oneOffNote = null,
        total12mEur = 1006.64,
        validUntil = "2026-11-28T10:00:00Z",
    )

    /** Electricity alone, the defaults (twelve months of consumption): Repsmock wins; 236,07 € less the first year. */
    val electricityProposal = singleProposal(
        id = "p-11",
        wishesSummary = "Precio fijo · potencia ajustable",
        before = electricity,
        after = repsmockOffer,
        before12mEur = 1242.71,
        why = "Potencia bajada a 3,45 kW y 12 meses de permanencia. Mockerdrola no ha podido igualarlo.",
        negotiationNote = "La mejor de 8 ofertas firmes. Mockerdrola ha intentado retenerte, pero no llega.",
        seals = sealsSignedBy("Firmada por Repsmock y firme durante 24 horas."),
    )

    private val fakenosaOffer = Offer(
        id = "o-17",
        service = ServiceKind.Gas,
        company = "Fakenosa",
        kindLabel = "Precio público",
        plan = "Gas Precio Fijo 12",
        highlights = listOf(
            Highlight("Precio", "Fijo 0,0530 €/kWh"),
            Highlight("Término fijo", "6,90 €/mes"),
            Highlight("Consumo", "8.052 kWh al año, 63 % calefacción"),
        ),
        monthlySchedule = listOf(PricePeriod(1, null, 53.98)),
        monthlyIsEstimate = true,
        permanenceMonths = 12,
        oneOffEur = 0.0,
        oneOffNote = null,
        total12mEur = 647.75,
        validUntil = "2026-11-28T10:00:00Z",
    )

    /** Energy, scenario A: electricity with Repsmock and gas with Fakenosa beat every pack; 371,77 € less the first year. */
    val energyProposal = Proposal(
        id = "p-40",
        service = ServiceKind.Energy,
        wishesSummary = "Luz y gas · precio fijo · potencia ajustable",
        kind = ProposalKind.Split,
        title = "Luz con Repsmock y gas con Fakenosa",
        changes = listOf(
            Change(ServiceKind.Electricity, electricity.asBefore(), repsmockOffer, -236.07),
            Change(ServiceKind.Gas, gas.asBefore(), fakenosaOffer, -135.70),
        ),
        beforeMonthlyEur = 168.85,
        afterMonthlyEur = 137.87,
        monthlyIsEstimate = true,
        beforeTotal12mEur = 2026.16,
        afterTotal12mEur = 1654.39,
        difference12mEur = -371.77,
        contrast = "Por separado ahorras 23,57 € al año frente al mejor pack (Pack Dúo de Falsesa).",
        why = "Potencia bajada a 3,45 kW y 12 meses de permanencia en los dos. " +
            "Por separado sale mejor que cualquier pack, y Mockerdrola no ha podido igualarlo.",
        negotiationNote = "La mejor de 4 combinaciones de luz y gas. Mockerdrola ha intentado retenerte, pero no llega.",
        seals = sealsSignedBy("Firmadas por Repsmock y Fakenosa y firmes durante 24 horas."),
    )

    /** Energy where what the holder has is the best for what they ask: no changes, no seals. */
    val keepProposal = Proposal(
        id = "p-41",
        service = ServiceKind.Energy,
        wishesSummary = "Luz y gas · precio fijo · sin permanencia",
        kind = ProposalKind.Keep,
        title = "Lo que ya tienes es lo mejor para lo que pides",
        changes = emptyList(),
        beforeMonthlyEur = 168.85,
        afterMonthlyEur = 168.85,
        monthlyIsEstimate = true,
        beforeTotal12mEur = 2026.16,
        afterTotal12mEur = 2026.16,
        difference12mEur = 0.0,
        contrast = "Ningún pack ni combinación por separado mejora lo que pagas hoy.",
        why = "Con tus límites (precio fijo y sin permanencia), ninguna oferta firme sale más barata el primer año que tus contratos actuales.",
        negotiationNote = "He comparado 4 combinaciones de luz y gas. Mockerdrola mantiene sus tarifas.",
        seals = emptyList(),
    )

    private val duoPack = Pack("k-3", "Pack Dúo")

    private val falsesaGreenOffer = Offer(
        id = "o-21",
        service = ServiceKind.Electricity,
        company = "Falsesa",
        kindLabel = "Pack luz y gas",
        plan = "Tarifa Verde",
        highlights = listOf(
            Highlight("Precio", "Tres tramos 0,2021 / 0,141 / 0,0978 €/kWh"),
            Highlight("Potencia", "3,45 kW (hoy 4,6 kW)"),
            Highlight("Origen", "Renovable"),
            Highlight("Pack", "Pack Dúo: luz y gas con Falsesa"),
        ),
        monthlySchedule = listOf(PricePeriod(1, null, 85.42)),
        monthlyIsEstimate = true,
        permanenceMonths = 0,
        oneOffEur = 0.0,
        oneOffNote = null,
        total12mEur = 1025.00,
        validUntil = "2026-11-28T10:00:00Z",
        pack = duoPack,
    )

    private val falsesaGasOffer = Offer(
        id = "o-22",
        service = ServiceKind.Gas,
        company = "Falsesa",
        kindLabel = "Pack luz y gas",
        plan = "Gas Fijo",
        highlights = listOf(
            Highlight("Precio", "Fijo 0,0600 €/kWh"),
            Highlight("Término fijo", "8,50 €/mes"),
            Highlight("Consumo", "8.052 kWh al año, 63 % calefacción"),
            Highlight("Pack", "Pack Dúo: luz y gas con Falsesa"),
        ),
        monthlySchedule = listOf(PricePeriod(1, null, 56.24)),
        monthlyIsEstimate = true,
        permanenceMonths = 0,
        oneOffEur = 0.0,
        oneOffNote = null,
        total12mEur = 674.88,
        validUntil = "2026-11-28T10:00:00Z",
        pack = duoPack,
    )

    /** Energy, scenario D (renewable only): Falsesa's Pack Dúo beats splitting by 26,89 €; 326,27 € less the first year. */
    val packProposal = Proposal(
        id = "p-41",
        service = ServiceKind.Energy,
        wishesSummary = "Luz y gas · renovable · potencia ajustable",
        kind = ProposalKind.Pack,
        title = "Pack Dúo de Falsesa",
        changes = listOf(
            Change(ServiceKind.Electricity, electricity.asBefore(), falsesaGreenOffer, -217.71),
            Change(ServiceKind.Gas, gas.asBefore(), falsesaGasOffer, -108.57),
        ),
        beforeMonthlyEur = 168.85,
        afterMonthlyEur = 141.66,
        monthlyIsEstimate = true,
        beforeTotal12mEur = 2026.16,
        afterTotal12mEur = 1699.89,
        difference12mEur = -326.27,
        contrast = "El Pack Dúo de Falsesa ahorra 26,89 € al año frente a la mejor opción por separado.",
        why = "Luz 100 % renovable, potencia bajada a 3,45 kW y sin permanencia. " +
            "Mockerdrola no tiene tarifa renovable, y el pack gana a contratar cada suministro por separado.",
        negotiationNote = "La mejor de 4 combinaciones de luz y gas. Mockerdrola no tiene tarifa renovable y no ha podido retenerte.",
        seals = sealsSignedBy("Firmadas por Falsesa y firmes durante 24 horas."),
    )

    /** The holder's services after authorizing the telecom proposal. */
    val servicesAfterAuthorize = listOf(
        electricity,
        gas,
        Service(
            kind = ServiceKind.Telecom,
            company = "Mockafone",
            plan = "One Familia",
            highlights = mockafoneOffer.highlights,
            monthlyEur = 68.0,
            monthlySchedule = promotionSchedule,
            monthlyIsEstimate = false,
            permanenceNote = "12 meses de permanencia",
            wishes = scenarioAWishes,
        ),
    )

    val portfolioAfterAuthorize = Portfolio(servicesAfterAuthorize, energy)
}
