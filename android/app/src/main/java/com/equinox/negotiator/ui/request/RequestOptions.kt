package com.equinox.negotiator.ui.request

import com.equinox.negotiator.domain.MobileData
import com.equinox.negotiator.domain.TvPackage
import com.equinox.negotiator.ui.formatEuros
import kotlin.math.roundToLong

/** The values each control offers, with the Spanish label shown on it. Values are those the server accepts. */

val FiberOptions = listOf(0 to "Sin fibra", 300 to "300 Mb", 600 to "600 Mb", 1000 to "1 Gb")

val MobileDataOptions = listOf(MobileData.Gb20 to "20 GB", MobileData.Unlimited to "Ilimitados")

val TvOptions = listOf(
    TvPackage.None to "Sin TV",
    TvPackage.Series to "Series",
    TvPackage.Football to "Fútbol",
    TvPackage.Full to "Todo",
)

/** 24 means any: the holder does not mind. */
val PermanenceOptions = listOf(0 to "Sin permanencia", 12 to "Hasta 12 meses", 24 to "Me da igual")

private val ConsumptionPresetsMonths = listOf(12, 6, 3)

/**
 * The window of consumption the market evaluates: 12, 6 or 3 months. A window that came from the agent and is not a
 * preset (say 4) is inserted in order so the current choice is always visible and is sent back unchanged.
 */
fun consumptionOptions(current: Int): List<Pair<Int, String>> =
    (ConsumptionPresetsMonths + current).distinct().sortedDescending().map { it to if (it == 1) "1 mes" else "$it meses" }

private val BudgetPresetsEur = listOf(60.0, 70.0, 80.0, 90.0)

/**
 * "Sin tope" and a few budgets; a budget that came from the service or from the agent and is not a preset is
 * inserted in order so the current choice is always visible.
 */
fun budgetOptions(current: Double?): List<Pair<Double?, String>> {
    val amounts = (BudgetPresetsEur + listOfNotNull(current)).distinct().sorted()
    return listOf<Pair<Double?, String>>(null to "Sin tope") + amounts.map { it to budgetLabel(it) }
}

private fun budgetLabel(amountEur: Double): String =
    if (amountEur == amountEur.roundToLong().toDouble()) "${amountEur.roundToLong()} €" else formatEuros(amountEur)
