package com.equinox.negotiator.data

import com.equinox.negotiator.domain.AgentEvent
import com.equinox.negotiator.domain.ElectricityWishes
import com.equinox.negotiator.domain.GasWishes
import com.equinox.negotiator.domain.MobileData
import com.equinox.negotiator.domain.Pack
import com.equinox.negotiator.domain.PricePeriod
import com.equinox.negotiator.domain.Proposal
import com.equinox.negotiator.domain.ProposalKind
import com.equinox.negotiator.domain.ServiceKind
import com.equinox.negotiator.domain.TelecomWishes
import com.equinox.negotiator.domain.TvPackage
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class AgentEventParserTest {

    @Test
    fun `parses a wishes event with its summary`() {
        val event = parseAgentEvent(Fixtures.WISHES_EVENT) as AgentEvent.WishesUnderstood

        assertEquals("1 Gb · 3 líneas ilimitadas · TV con fútbol", event.summary)
        assertEquals(
            TelecomWishes(1000, 3, MobileData.Unlimited, TvPackage.Football, maxPermanenceMonths = 24, maxMonthlyEur = null),
            event.wishes,
        )
    }

    @Test
    fun `a wishes event with its service parses the same`() {
        val event = parseAgentEvent(Fixtures.TELECOM_WISHES_WITH_SERVICE) as AgentEvent.WishesUnderstood

        assertEquals(ServiceKind.Telecom, event.wishes.service)
    }

    @Test
    fun `a gas wishes event is gas`() {
        val event = parseAgentEvent(Fixtures.GAS_WISHES_EVENT) as AgentEvent.WishesUnderstood

        assertEquals(GasWishes(acceptIndexed = false, maxPermanenceMonths = 0), event.wishes)
    }

    @Test
    fun `an energy wishes event has the electricity shape with gas on`() {
        val event = parseAgentEvent(Fixtures.ENERGY_WISHES_EVENT) as AgentEvent.WishesUnderstood

        assertEquals(ServiceKind.Energy, event.wishes.service)
        assertEquals(ElectricityWishes(renewableOnly = true, acceptIndexed = false, maxPermanenceMonths = 0, adjustPower = false, withGas = true), event.wishes)
    }

    @Test
    fun `a wishes event without consumption_months means twelve`() {
        assertEquals(12, ((parseAgentEvent(Fixtures.ENERGY_WISHES_EVENT) as AgentEvent.WishesUnderstood).wishes as ElectricityWishes).consumptionMonths)
    }

    @Test
    fun `a wishes event carries the consumption window the agent chose`() {
        val data = Fixtures.ENERGY_WISHES_EVENT.replace("\"adjust_power\": false", "\"adjust_power\": false, \"consumption_months\": 4")

        val wishes = (parseAgentEvent(data) as AgentEvent.WishesUnderstood).wishes

        assertEquals(ElectricityWishes(true, false, 0, false, withGas = true, consumptionMonths = 4), wishes)
    }

    @Test
    fun `an unknown service on a wishes event is ignored and the shape decides`() {
        val data = Fixtures.GAS_WISHES_EVENT.replace("\"gas\"", "\"water\"")

        assertEquals(ServiceKind.Gas, (parseAgentEvent(data) as AgentEvent.WishesUnderstood).wishes.service)
    }

    @Test
    fun `parses an unclear event`() {
        assertEquals(
            AgentEvent.Unclear("No sé qué servicio quieres negociar. Dime uno cada vez, por ejemplo «bájame la luz»."),
            parseAgentEvent(Fixtures.UNCLEAR_EVENT),
        )
    }

    @Test
    fun `parses a step event`() {
        assertEquals(AgentEvent.Step("Pido oferta a las cinco operadoras."), parseAgentEvent(Fixtures.STEP_EVENT))
    }

    private fun proposal(event: String): Proposal = (parseAgentEvent(event) as AgentEvent.ProposalReady).proposal

    @Test
    fun `parses a proposal of one change with its combined figures`() {
        val proposal = proposal(Fixtures.PROPOSAL_EVENT)

        assertEquals("p-7", proposal.id)
        assertEquals(ServiceKind.Telecom, proposal.service)
        assertEquals(ProposalKind.Single, proposal.kind)
        assertEquals("Mockafone, One Familia", proposal.title)
        assertEquals(1, proposal.changes.size)
        assertEquals(ServiceKind.Telecom, proposal.changes.single().service)
        assertEquals(60.0, proposal.changes.single().difference12mEur, 0.001)
        assertEquals("1 Gb · 3 líneas ilimitadas · TV con series", proposal.wishesSummary)
        assertEquals(68.0, proposal.beforeMonthlyEur, 0.001)
        assertEquals(68.0, proposal.afterMonthlyEur, 0.001)
        assertEquals(816.0, proposal.beforeTotal12mEur, 0.001)
        assertEquals(876.0, proposal.afterTotal12mEur, 0.001)
        assertNull(proposal.contrast)
        assertEquals(60.0, proposal.difference12mEur, 0.001)
        assertEquals("La mejor de 4 ofertas firmes. Mockvistar ha intentado retenerte, pero no llega.", proposal.negotiationNote)
        assertEquals(listOf("identity", "authentic_offer", "within_limits"), proposal.seals.map { it.kind })
    }

    @Test
    fun `parses a proposal of two changes in the order the service sends them`() {
        val proposal = proposal(Fixtures.ENERGY_PROPOSAL_EVENT)

        assertEquals(ServiceKind.Energy, proposal.service)
        assertEquals(ProposalKind.Split, proposal.kind)
        assertEquals("Luz con Repsmock y gas con Fakenosa", proposal.title)
        assertEquals(listOf(ServiceKind.Electricity, ServiceKind.Gas), proposal.changes.map { it.service })
        assertEquals(listOf("Repsmock", "Fakenosa"), proposal.changes.map { it.after.company })
        assertEquals(listOf(ServiceKind.Electricity, ServiceKind.Gas), proposal.changes.map { it.after.service })
        assertEquals(listOf("Mockerdrola", "Mockerdrola"), proposal.changes.map { it.before.company })
        assertEquals(listOf(-236.07, -135.70), proposal.changes.map { it.difference12mEur })
        assertEquals(168.85, proposal.beforeMonthlyEur, 0.001)
        assertEquals(137.87, proposal.afterMonthlyEur, 0.001)
        assertEquals(true, proposal.monthlyIsEstimate)
        assertEquals(2026.16, proposal.beforeTotal12mEur, 0.001)
        assertEquals(1654.39, proposal.afterTotal12mEur, 0.001)
        assertEquals(-371.77, proposal.difference12mEur, 0.001)
        assertEquals(
            "Por separado ahorras 23,57 € al año frente al mejor pack (Pack Dúo de Falsesa).",
            proposal.contrast,
        )
    }

    @Test
    fun `parses a keep proposal with no changes and today's figures`() {
        val proposal = proposal(Fixtures.KEEP_PROPOSAL_EVENT)

        assertEquals(ProposalKind.Keep, proposal.kind)
        assertEquals("Lo que ya tienes es lo mejor para lo que pides", proposal.title)
        assertTrue(proposal.changes.isEmpty())
        assertEquals(168.85, proposal.beforeMonthlyEur, 0.001)
        assertEquals(proposal.beforeTotal12mEur, proposal.afterTotal12mEur, 0.001)
        assertEquals(0.0, proposal.difference12mEur, 0.001)
        assertEquals("Ningún pack ni combinación por separado mejora lo que pagas hoy.", proposal.contrast)
        assertTrue(proposal.seals.isEmpty())
    }

    @Test
    fun `a proposal other than keep with no changes is rejected`() {
        val empty = Fixtures.KEEP_PROPOSAL.replace("\"keep\"", "\"single\"")

        assertTrue(runCatching { proposal("""{"type": "proposal", "proposal": $empty}""") }.isFailure)
    }

    @Test
    fun `parses a pack offer with its pack`() {
        val event = Fixtures.ENERGY_PROPOSAL.replace(Fixtures.GAS_OFFER, Fixtures.PACK_OFFER).replace("\"split\"", "\"pack\"")

        val proposal = proposal("""{"type": "proposal", "proposal": $event}""")

        val offer = proposal.changes[1].after
        assertEquals(ProposalKind.Pack, proposal.kind)
        assertEquals("Pack luz y gas", offer.kindLabel)
        assertEquals(Pack("k-3", "Pack Dúo"), offer.pack)
        assertEquals("Pack Dúo: luz y gas con Falsesa", offer.highlights.last().value)
        assertNull(proposal.changes[0].after.pack)
    }

    @Test
    fun `a proposal before has no wishes and no highlights`() {
        val before = proposal(Fixtures.PROPOSAL_EVENT).changes.single().before

        assertEquals("Mockvistar", before.company)
        assertEquals(68.0, before.monthlyEur, 0.001)
        assertEquals("Te quedan 6 meses de permanencia", before.permanenceNote)
        assertEquals(listOf(PricePeriod(1, null, 68.0)), before.monthlySchedule)
        assertTrue(before.highlights.isEmpty())
        assertNull(before.wishes)
    }

    @Test
    fun `parses the offer with its schedule, permanence and one-off costs`() {
        val offer = proposal(Fixtures.PROPOSAL_EVENT).changes.single().after

        assertEquals("o-3", offer.id)
        assertEquals(ServiceKind.Telecom, offer.service)
        assertEquals("Mockafone", offer.company)
        assertEquals("Captación por portabilidad", offer.kindLabel)
        assertEquals("One Familia", offer.plan)
        assertEquals(listOf("1 Gb", "3 líneas ilimitadas", "Series y cine"), offer.highlights.map { it.value })
        assertEquals(listOf(PricePeriod(1, 12, 68.00), PricePeriod(13, null, 85.00)), offer.monthlySchedule)
        assertEquals(12, offer.permanenceMonths)
        assertEquals(60.0, offer.oneOffEur, 0.001)
        assertEquals("60 € por dejar tu permanencia actual", offer.oneOffNote)
        assertEquals(876.0, offer.total12mEur, 0.001)
        assertEquals("2026-11-28T10:00:00Z", offer.validUntil)
    }

    @Test
    fun `an offer may have a single period and no one-off note`() {
        val event = """{"type": "proposal", "proposal": ${Fixtures.PROPOSAL.replace(Fixtures.OFFER, Fixtures.PUBLIC_OFFER)}}"""

        val offer = proposal(event).changes.single().after

        assertEquals(listOf(PricePeriod(1, null, 27.00)), offer.monthlySchedule)
        assertNull(offer.oneOffNote)
        assertEquals(0, offer.permanenceMonths)
    }

    @Test
    fun `parses an error event`() {
        assertEquals(
            AgentEvent.Failure("El agente no ha podido terminar. Vuelve a intentarlo."),
            parseAgentEvent(Fixtures.ERROR_EVENT),
        )
    }

    @Test
    fun `ignores an event type it does not know`() {
        assertNull(parseAgentEvent("""{"type": "heartbeat"}"""))
    }
}
