package com.equinox.negotiator.data

import com.equinox.negotiator.domain.ElectricityWishes
import com.equinox.negotiator.domain.Energy
import com.equinox.negotiator.domain.GasWishes
import com.equinox.negotiator.domain.GoalRequest
import com.equinox.negotiator.domain.MobileData
import com.equinox.negotiator.domain.PricePeriod
import com.equinox.negotiator.domain.ServiceKind
import com.equinox.negotiator.domain.TelecomWishes
import com.equinox.negotiator.domain.TvPackage
import com.equinox.negotiator.ui.preview.SampleData
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DtosTest {
    private fun parse(json: String): JsonObject = Json.parseToJsonElement(json) as JsonObject

    @Test
    fun `parses the services with price, permanence note and wishes`() {
        val services = NegotiatorJson.decodeFromString<ServicesResponseDto>(Fixtures.SERVICES_RESPONSE).toDomain().services

        assertEquals(listOf(ServiceKind.Electricity, ServiceKind.Gas, ServiceKind.Telecom), services.map { it.kind })
        val (electricity, _, telecom) = services
        assertEquals(ServiceKind.Electricity, electricity.kind)
        assertEquals(103.56, electricity.monthlyEur, 0.001)
        assertEquals(true, electricity.monthlyIsEstimate)
        assertNull(electricity.permanenceNote)
        assertEquals(ElectricityWishes(renewableOnly = false, acceptIndexed = false, maxPermanenceMonths = 24, adjustPower = true), electricity.wishes)

        assertEquals(ServiceKind.Telecom, telecom.kind)
        assertEquals("Fusión 2 líneas", telecom.plan)
        assertEquals(68.0, telecom.monthlyEur, 0.001)
        assertEquals("Te quedan 6 meses de permanencia", telecom.permanenceNote)
        assertEquals(
            TelecomWishes(1000, 2, MobileData.Unlimited, TvPackage.None, maxPermanenceMonths = 24, maxMonthlyEur = null),
            telecom.wishes,
        )
        assertEquals(listOf("Fibra", "Móvil", "TV"), telecom.highlights.map { it.label })
    }

    @Test
    fun `parses the gas card with its highlights, estimate and wishes`() {
        val gas = NegotiatorJson.decodeFromString<ServiceDto>(Fixtures.GAS_SERVICE).toDomain()

        assertEquals(ServiceKind.Gas, gas.kind)
        assertEquals("Gas Tarifa Fija", gas.plan)
        assertEquals(65.29, gas.monthlyEur, 0.001)
        assertTrue(gas.monthlyIsEstimate)
        assertEquals(listOf("Precio", "Término fijo", "Consumo"), gas.highlights.map { it.label })
        assertNull(gas.packNote)
        assertEquals(GasWishes(acceptIndexed = false, maxPermanenceMonths = 24), gas.wishes)
    }

    @Test
    fun `a card of a contracted pack carries its pack note`() {
        val gas = NegotiatorJson.decodeFromString<ServiceDto>(Fixtures.PACK_GAS_SERVICE).toDomain()

        assertEquals("Pack Dúo: luz y gas con Falsesa", gas.packNote)
    }

    @Test
    fun `parses the energy block with electricity wishes that apply to both supplies`() {
        val portfolio = NegotiatorJson.decodeFromString<ServicesResponseDto>(Fixtures.SERVICES_RESPONSE).toDomain()

        assertEquals(
            Energy(
                ElectricityWishes(renewableOnly = false, acceptIndexed = false, maxPermanenceMonths = 24, adjustPower = true, withGas = true),
                "Luz y gas · precio fijo · potencia ajustable",
                togetherByDefault = false,
            ),
            portfolio.energy,
        )
        assertEquals(ServiceKind.Energy, portfolio.energy!!.wishes.service)
    }

    @Test
    fun `services without an energy block have no portfolio energy`() {
        val portfolio = NegotiatorJson.decodeFromString<ServicesResponseDto>("""{"services": [${Fixtures.TELECOM_SERVICE}]}""").toDomain()

        assertNull(portfolio.energy)
    }

    @Test
    fun `a service after contracting a promotion carries its open schedule`() {
        val service = NegotiatorJson.decodeFromString<ServiceDto>(Fixtures.CONTRACTED_TELECOM_SERVICE).toDomain()

        assertEquals(listOf(PricePeriod(1, 12, 68.0), PricePeriod(13, null, 85.0)), service.monthlySchedule)
        assertEquals(12, service.monthlySchedule.first().months)
        assertNull(service.monthlySchedule.last().months)
    }

    @Test
    fun `a service without schedule is one open period at its monthly price`() {
        val service = NegotiatorJson.decodeFromString<ServiceDto>(
            """{"kind": "telecom", "company": "Mockvistar", "plan": "Fusión", "monthly_eur": 68.00}""",
        ).toDomain()

        assertEquals(listOf(PricePeriod(1, null, 68.0)), service.monthlySchedule)
    }

    @Test
    fun `a budget in the wishes is a number`() {
        val wishes = parse(Fixtures.TELECOM_WISHES.replace("null", "80.5")).toWishes() as TelecomWishes

        assertEquals(80.5, wishes.maxMonthlyEur!!, 0.001)
    }

    @Test
    fun `every telecom value of the contract maps to the domain`() {
        fun wishes(data: String, tv: String) = parse(
            """{"fiber_mbps": 0, "mobile_lines": 0, "mobile_data": "$data", "tv": "$tv", "max_permanence_months": 0}""",
        ).toWishes() as TelecomWishes

        assertEquals(MobileData.Gb20, wishes("20gb", "none").mobileData)
        assertEquals(
            listOf(TvPackage.None, TvPackage.Series, TvPackage.Football, TvPackage.Full),
            listOf("none", "series", "football", "full").map { wishes("unlimited", it).tv },
        )
    }

    @Test
    fun `the form body carries the wishes with an explicit null budget`() {
        val wishes = TelecomWishes(1000, 3, MobileData.Unlimited, TvPackage.Series, maxPermanenceMonths = 24, maxMonthlyEur = null)

        val body = NegotiatorJson.encodeToString(GoalRequest.Form(wishes).toRequestJson())

        assertEquals(
            """{"service":"telecom","wishes":{"fiber_mbps":1000,"mobile_lines":3,"mobile_data":"unlimited","tv":"series","max_permanence_months":24,"max_monthly_eur":null}}""",
            body,
        )
    }

    @Test
    fun `the form body of electricity carries its switches`() {
        val wishes = ElectricityWishes(renewableOnly = true, acceptIndexed = false, maxPermanenceMonths = 0, adjustPower = true)

        val body = NegotiatorJson.encodeToString(GoalRequest.Form(wishes).toRequestJson())

        assertEquals(
            """{"service":"electricity","wishes":{"renewable_only":true,"accept_indexed":false,"max_permanence_months":0,"adjust_power":true,"consumption_months":12}}""",
            body,
        )
    }

    @Test
    fun `the electricity form body carries the consumption window the holder picked`() {
        val body = NegotiatorJson.encodeToString(
            GoalRequest.Form(SampleData.electricityWishes.withConsumptionMonths(3)).toRequestJson(),
        )

        assertEquals(
            """{"service":"electricity","wishes":{"renewable_only":false,"accept_indexed":false,"max_permanence_months":24,"adjust_power":true,"consumption_months":3}}""",
            body,
        )
    }

    @Test
    fun `the energy form body keeps a consumption window that is not an option`() {
        val body = NegotiatorJson.encodeToString(
            GoalRequest.Form(SampleData.energyWishes.withConsumptionMonths(4)).toRequestJson(),
        )

        assertEquals(
            """{"service":"energy","wishes":{"renewable_only":false,"accept_indexed":false,"max_permanence_months":24,"adjust_power":true,"consumption_months":4}}""",
            body,
        )
    }

    @Test
    fun `electricity wishes without consumption_months mean twelve`() {
        val wishes = parse("""{"renewable_only": true, "accept_indexed": false, "max_permanence_months": 0, "adjust_power": false}""").toWishes()

        assertEquals(12, (wishes as ElectricityWishes).consumptionMonths)
    }

    @Test
    fun `electricity wishes with consumption_months keep it, also as energy`() {
        val json = parse("""{"renewable_only": true, "accept_indexed": false, "max_permanence_months": 0, "adjust_power": false, "consumption_months": 6}""")

        assertEquals(6, (json.toWishes() as ElectricityWishes).consumptionMonths)
        assertEquals(ElectricityWishes(true, false, 0, false, withGas = true, consumptionMonths = 6), json.toWishes(energy = true))
    }

    @Test
    fun `the energy form body sends service energy with the electricity wishes`() {
        val body = NegotiatorJson.encodeToString(GoalRequest.Form(SampleData.energyWishes.withMaxPermanence(0)).toRequestJson())

        assertEquals(
            """{"service":"energy","wishes":{"renewable_only":false,"accept_indexed":false,"max_permanence_months":0,"adjust_power":true,"consumption_months":12}}""",
            body,
        )
    }

    @Test
    fun `the gas form body carries its two limits`() {
        val body = NegotiatorJson.encodeToString(GoalRequest.Form(GasWishes(acceptIndexed = true, maxPermanenceMonths = 12)).toRequestJson())

        assertEquals("""{"service":"gas","wishes":{"accept_indexed":true,"max_permanence_months":12}}""", body)
    }

    @Test
    fun `the text body carries the sentence only, no service and no wishes`() {
        val body = NegotiatorJson.encodeToString(GoalRequest.Text("luz y gas, sin permanencia").toRequestJson())

        assertEquals("""{"text":"luz y gas, sin permanencia"}""", body)
    }
}
