package com.equinox.negotiator.ui

import com.equinox.negotiator.domain.Offer
import com.equinox.negotiator.domain.PricePeriod
import com.equinox.negotiator.domain.Service
import java.text.DecimalFormat
import java.text.DecimalFormatSymbols
import java.util.Locale
import kotlin.math.abs
import kotlin.math.roundToLong

private val spanish = Locale.forLanguageTag("es-ES")

/** "912,40 €". */
fun formatEuros(amount: Double): String =
    DecimalFormat("#,##0.00", DecimalFormatSymbols(spanish)).format(amount) + " €"

/** "111 €" in whole euros, with a thousands separator from 1.000. */
private fun formatWholeEuros(amount: Double): String =
    DecimalFormat("#,##0", DecimalFormatSymbols(spanish)).format(amount.roundToLong()) + " €"

/** "68,00 €/mes", or "unos 73 €/mes" when the amount is an estimate. */
fun formatMonthly(amountEur: Double, isEstimate: Boolean): String =
    if (isEstimate) "unos ${formatWholeEuros(amountEur)}/mes" else "${formatEuros(amountEur)}/mes"

fun Service.monthlyText(): String = formatMonthly(monthlyEur, monthlyIsEstimate)

/**
 * The month-by-month price: [first] is the big figure ("68,00 €/mes") and [then] says how long it lasts and what
 * follows ("los 12 primeros meses, luego 85,00 €/mes"); null when the price is the same every month.
 */
data class PriceText(val first: String, val then: String?) {
    /** Both parts as one sentence. */
    val sentence: String get() = listOfNotNull(first, then).joinToString(" ")
}

fun priceText(schedule: List<PricePeriod>, isEstimate: Boolean): PriceText {
    val first = schedule.first()
    val later = schedule.drop(1)
    val months = first.months
    val then = if (later.isEmpty() || months == null) {
        null
    } else {
        "los $months primeros meses, " + later.joinToString(", ") { "luego ${formatMonthly(it.monthlyEur, isEstimate)}" }
    }
    return PriceText(formatMonthly(first.monthlyEur, isEstimate), then)
}

fun Offer.priceText(): PriceText = priceText(monthlySchedule, monthlyIsEstimate)

/** A single period reads as the monthly price of the service today; more than one, as the offer does. */
fun Service.priceText(): PriceText =
    if (monthlySchedule.size > 1) priceText(monthlySchedule, monthlyIsEstimate) else PriceText(monthlyText(), null)

enum class DifferenceTone { Saving, ExtraCost, Neutral }

data class DifferenceLabel(val text: String, val tone: DifferenceTone)

/**
 * Over the first year: negative is a saving ("El primer año: 32,40 € menos"), positive an extra cost
 * ("El primer año: 60 € más"). Whole amounts show no cents.
 */
fun difference12mLabel(differenceEur: Double): DifferenceLabel {
    val amount = abs(differenceEur)
    if (amount.roundToLong() == 0L) return DifferenceLabel("El primer año: mismo coste", DifferenceTone.Neutral)
    val cents = (amount * 100).roundToLong()
    val text = if (cents % 100 == 0L) formatWholeEuros(amount) else formatEuros(cents / 100.0)
    return if (differenceEur < 0) {
        DifferenceLabel("El primer año: $text menos", DifferenceTone.Saving)
    } else {
        DifferenceLabel("El primer año: $text más", DifferenceTone.ExtraCost)
    }
}

/** "12 meses de permanencia" or "Sin permanencia". */
fun permanenceText(months: Int): String = if (months == 0) "Sin permanencia" else "$months meses de permanencia"
