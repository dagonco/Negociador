package com.equinox.negotiator.domain

import com.equinox.negotiator.ui.preview.SampleData
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class WishesTest {
    private val wishes = SampleData.telecomWishes

    @Test
    fun `lines stay between zero and five`() {
        assertEquals(0, wishes.withMobileLines(-1).mobileLines)
        assertEquals(5, wishes.withMobileLines(9).mobileLines)
        assertEquals(3, wishes.withMobileLines(3).mobileLines)
    }

    @Test
    fun `the stepper knows its limits`() {
        assertFalse(wishes.withMobileLines(0).canChangeLines(-1))
        assertTrue(wishes.withMobileLines(0).canChangeLines(+1))
        assertFalse(wishes.withMobileLines(5).canChangeLines(+1))
        assertTrue(wishes.withMobileLines(5).canChangeLines(-1))
    }

    @Test
    fun `editing returns a copy and leaves the original alone`() {
        val edited = wishes.withMobileLines(3).copy(tv = TvPackage.Football, maxMonthlyEur = 80.0).withMaxPermanence(0)

        assertEquals(TelecomWishes(1000, 3, MobileData.Unlimited, TvPackage.Football, 0, 80.0), edited)
        assertEquals(2, wishes.mobileLines)
    }

    @Test
    fun `a telecom form with no fiber, no lines and no TV is empty`() {
        assertFalse(wishes.isEmpty)
        assertTrue(wishes.copy(fiberMbps = 0, mobileLines = 0, tv = TvPackage.None).isEmpty)
        assertFalse(wishes.copy(fiberMbps = 0, mobileLines = 0, tv = TvPackage.Full).isEmpty)
    }

    @Test
    fun `the permanence limit of electricity is edited like the telecom one`() {
        val edited = SampleData.electricityWishes.withMaxPermanence(12)

        assertEquals(12, edited.maxPermanenceMonths)
        assertFalse(edited.isEmpty)
        assertEquals(ServiceKind.Electricity, edited.service)
    }

    @Test
    fun `the same electricity controls serve energy, which negotiates both supplies`() {
        val energy = SampleData.energyWishes

        assertEquals(ServiceKind.Energy, energy.service)
        assertEquals(ServiceKind.Energy, energy.withMaxPermanence(0).service)
        assertEquals(ServiceKind.Energy, energy.copy(renewableOnly = true).service)
    }

    @Test
    fun `electricity looks at twelve months of consumption unless told otherwise`() {
        assertEquals(12, SampleData.electricityWishes.consumptionMonths)
        assertEquals(12, SampleData.energyWishes.consumptionMonths)
    }

    @Test
    fun `the consumption window is edited on a copy and keeps the energy switch`() {
        val edited = SampleData.energyWishes.withConsumptionMonths(3)

        assertEquals(3, edited.consumptionMonths)
        assertEquals(ServiceKind.Energy, edited.service)
        assertEquals(12, SampleData.energyWishes.consumptionMonths)
    }

    @Test
    fun `gas wishes are two limits and can always be sent`() {
        val gas = SampleData.gasWishes.withMaxPermanence(12)

        assertEquals(GasWishes(acceptIndexed = false, maxPermanenceMonths = 12), gas)
        assertEquals(ServiceKind.Gas, gas.service)
        assertFalse(gas.isEmpty)
    }
}
