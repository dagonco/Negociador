package com.equinox.negotiator.domain

/** What the holder is looking for, one object per service (the `wishes` of the server API). Immutable: edits return copies. */
sealed interface Wishes {
    val service: ServiceKind

    /** 0 means no permanence, 24 means any. */
    val maxPermanenceMonths: Int

    /** Nothing to negotiate, so the form cannot be sent. */
    val isEmpty: Boolean

    fun withMaxPermanence(months: Int): Wishes
}

enum class MobileData { Gb20, Unlimited }

enum class TvPackage { None, Series, Football, Full }

data class TelecomWishes(
    /** 0 means no fiber. */
    val fiberMbps: Int,
    val mobileLines: Int,
    val mobileData: MobileData,
    val tv: TvPackage,
    override val maxPermanenceMonths: Int,
    /** Null means no limit; it applies to every month of an offer. */
    val maxMonthlyEur: Double?,
) : Wishes {
    override val service: ServiceKind get() = ServiceKind.Telecom

    /** No fiber, no lines and no TV. */
    override val isEmpty: Boolean get() = fiberMbps == 0 && mobileLines == 0 && tv == TvPackage.None

    fun withMobileLines(lines: Int) = copy(mobileLines = lines.coerceIn(MIN_LINES, MAX_LINES))

    fun canChangeLines(delta: Int) = mobileLines + delta in MIN_LINES..MAX_LINES

    override fun withMaxPermanence(months: Int) = copy(maxPermanenceMonths = months)

    companion object {
        const val MIN_LINES = 0
        const val MAX_LINES = 5
    }
}

/**
 * [withGas]: the wishes of electricity and gas negotiated together; they have the electricity shape and apply to both
 * supplies (the service reads [renewableOnly] and [adjustPower] for electricity only). [consumptionMonths] (1 to 12): the
 * market evaluates the holder's last N months of consumption, projected to a year.
 */
data class ElectricityWishes(
    val renewableOnly: Boolean,
    val acceptIndexed: Boolean,
    override val maxPermanenceMonths: Int,
    val adjustPower: Boolean,
    val withGas: Boolean = false,
    val consumptionMonths: Int = DEFAULT_CONSUMPTION_MONTHS,
) : Wishes {
    override val service: ServiceKind get() = if (withGas) ServiceKind.Energy else ServiceKind.Electricity

    override val isEmpty: Boolean get() = false

    fun withConsumptionMonths(months: Int) = copy(consumptionMonths = months)

    companion object {
        const val DEFAULT_CONSUMPTION_MONTHS = 12
    }

    override fun withMaxPermanence(months: Int) = copy(maxPermanenceMonths = months)
}

/** [acceptIndexed] false excludes the TUR, the regulated tariff revised every quarter. */
data class GasWishes(
    val acceptIndexed: Boolean,
    override val maxPermanenceMonths: Int,
) : Wishes {
    override val service: ServiceKind get() = ServiceKind.Gas

    override val isEmpty: Boolean get() = false

    override fun withMaxPermanence(months: Int) = copy(maxPermanenceMonths = months)
}
