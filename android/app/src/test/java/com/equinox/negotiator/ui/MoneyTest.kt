package com.equinox.negotiator.ui

import com.equinox.negotiator.domain.PricePeriod
import com.equinox.negotiator.ui.preview.SampleData
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class MoneyTest {

    @Test
    fun `euros use the Spanish decimal comma`() {
        assertEquals("912,40 €", formatEuros(912.40))
    }

    @Test
    fun `a monthly price shows two decimals`() {
        assertEquals("68,00 €/mes", formatMonthly(68.0, isEstimate = false))
    }

    @Test
    fun `an estimate is rounded to whole euros and says unos`() {
        assertEquals("unos 73 €/mes", formatMonthly(73.4, isEstimate = true))
    }

    @Test
    fun `a promotion of twelve months then the price that stays`() {
        val price = priceText(listOf(PricePeriod(1, 12, 68.00), PricePeriod(13, null, 85.00)), isEstimate = false)

        assertEquals("68,00 €/mes", price.first)
        assertEquals("los 12 primeros meses, luego 85,00 €/mes", price.then)
        assertEquals("68,00 €/mes los 12 primeros meses, luego 85,00 €/mes", price.sentence)
    }

    @Test
    fun `a promotion of six months`() {
        val price = priceText(listOf(PricePeriod(1, 6, 53.60), PricePeriod(7, null, 67.00)), isEstimate = false)

        assertEquals("53,60 €/mes los 6 primeros meses, luego 67,00 €/mes", price.sentence)
    }

    @Test
    fun `a single open period is just the monthly price`() {
        val price = priceText(listOf(PricePeriod(1, null, 27.00)), isEstimate = false)

        assertEquals("27,00 €/mes", price.sentence)
        assertNull(price.then)
    }

    @Test
    fun `an electricity estimate in one open period`() {
        assertEquals("unos 104 €/mes", priceText(listOf(PricePeriod(1, null, 103.56)), isEstimate = true).sentence)
    }

    @Test
    fun `the prices of the sample data read as in the contract`() {
        assertEquals("68,00 €/mes", SampleData.telecom.monthlyText())
        assertEquals("unos 104 €/mes", SampleData.electricity.monthlyText())
        assertEquals("68,00 €/mes los 12 primeros meses, luego 85,00 €/mes", SampleData.mockafoneOffer.priceText().sentence)
    }

    @Test
    fun `a service shows its schedule only when it has more than one period`() {
        val contracted = SampleData.servicesAfterAuthorize.last()

        assertEquals("68,00 €/mes los 12 primeros meses, luego 85,00 €/mes", contracted.priceText().sentence)
        assertEquals("68,00 €/mes", SampleData.telecom.priceText().sentence)
        assertEquals("unos 104 €/mes", SampleData.electricity.priceText().sentence)
    }

    @Test
    fun `scenario A reads 60 euros more the first year`() {
        val label = difference12mLabel(SampleData.proposal.difference12mEur)

        assertEquals(DifferenceLabel("El primer año: 60 € más", DifferenceTone.ExtraCost), label)
    }

    @Test
    fun `less the first year is a saving and keeps its cents`() {
        assertEquals(DifferenceLabel("El primer año: 32,40 € menos", DifferenceTone.Saving), difference12mLabel(-32.40))
    }

    @Test
    fun `thousands get a separator`() {
        assertEquals("El primer año: 1.250 € más", difference12mLabel(1250.0).text)
        assertEquals("El primer año: 1.077,36 € más", difference12mLabel(1077.36).text)
    }

    @Test
    fun `no difference is neutral`() {
        assertEquals(DifferenceLabel("El primer año: mismo coste", DifferenceTone.Neutral), difference12mLabel(0.2))
    }

    @Test
    fun `permanence in months or none`() {
        assertEquals("12 meses de permanencia", permanenceText(12))
        assertEquals("Sin permanencia", permanenceText(0))
    }
}
