package com.equinox.negotiator.ui.request

import org.junit.Assert.assertEquals
import org.junit.Test

class RequestOptionsTest {

    @Test
    fun `no budget offers the presets and none is limit-free`() {
        assertEquals(
            listOf("Sin tope", "60 €", "70 €", "80 €", "90 €"),
            budgetOptions(null).map { it.second },
        )
    }

    @Test
    fun `a preset budget is not duplicated`() {
        assertEquals(5, budgetOptions(80.0).size)
    }

    @Test
    fun `a budget that is not a preset is inserted in order`() {
        val options = budgetOptions(75.0)

        assertEquals(listOf("Sin tope", "60 €", "70 €", "75 €", "80 €", "90 €"), options.map { it.second })
        assertEquals(75.0, options[3].first)
    }

    @Test
    fun `a budget with cents keeps them`() {
        assertEquals("72,50 €", budgetOptions(72.5)[3].second)
    }

    @Test
    fun `the consumption window offers twelve, six and three months`() {
        assertEquals(listOf(12, 6, 3), consumptionOptions(12).map { it.first })
        assertEquals(listOf("12 meses", "6 meses", "3 meses"), consumptionOptions(12).map { it.second })
    }

    @Test
    fun `a consumption window the agent chose is inserted in order so it stays visible`() {
        val options = consumptionOptions(4)

        assertEquals(listOf(12, 6, 4, 3), options.map { it.first })
        assertEquals("4 meses", options[2].second)
        assertEquals("1 mes", consumptionOptions(1).last().second)
    }

    @Test
    fun `values are those of the contract`() {
        assertEquals(listOf(0, 300, 600, 1000), FiberOptions.map { it.first })
        assertEquals(listOf(0, 12, 24), PermanenceOptions.map { it.first })
    }
}
