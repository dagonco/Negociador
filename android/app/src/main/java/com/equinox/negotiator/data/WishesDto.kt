package com.equinox.negotiator.data

import com.equinox.negotiator.domain.ElectricityWishes
import com.equinox.negotiator.domain.GasWishes
import com.equinox.negotiator.domain.MobileData
import com.equinox.negotiator.domain.TelecomWishes
import com.equinox.negotiator.domain.TvPackage
import com.equinox.negotiator.domain.Wishes
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.decodeFromJsonElement
import kotlinx.serialization.json.encodeToJsonElement

@Serializable
data class TelecomWishesDto(
    @SerialName("fiber_mbps") val fiberMbps: Int,
    @SerialName("mobile_lines") val mobileLines: Int,
    @SerialName("mobile_data") val mobileData: String,
    val tv: String,
    @SerialName("max_permanence_months") val maxPermanenceMonths: Int,
    @SerialName("max_monthly_eur") val maxMonthlyEur: Double? = null,
)

@Serializable
data class ElectricityWishesDto(
    @SerialName("renewable_only") val renewableOnly: Boolean,
    @SerialName("accept_indexed") val acceptIndexed: Boolean,
    @SerialName("max_permanence_months") val maxPermanenceMonths: Int,
    @SerialName("adjust_power") val adjustPower: Boolean,
    /** Absent means 12, the whole year. */
    @SerialName("consumption_months") val consumptionMonths: Int = ElectricityWishes.DEFAULT_CONSUMPTION_MONTHS,
)

@Serializable
data class GasWishesDto(
    @SerialName("accept_indexed") val acceptIndexed: Boolean,
    @SerialName("max_permanence_months") val maxPermanenceMonths: Int,
)

/**
 * The object has no `kind` of its own: telecom wishes carry `fiber_mbps`, electricity (and energy, which has its
 * shape) `renewable_only`, gas only the two limits. Energy wishes are told apart by where they come from: [energy]
 * is true when the event says `"service": "energy"`, and then they keep the switch of electricity and gas together.
 */
fun JsonObject.toWishes(energy: Boolean = false): Wishes = when {
    "fiber_mbps" in this -> NegotiatorJson.decodeFromJsonElement<TelecomWishesDto>(this).toDomain()
    "renewable_only" in this -> NegotiatorJson.decodeFromJsonElement<ElectricityWishesDto>(this).toDomain(withGas = energy)
    else -> NegotiatorJson.decodeFromJsonElement<GasWishesDto>(this).toDomain()
}

fun Wishes.toJson(): JsonElement = when (this) {
    is TelecomWishes -> NegotiatorJson.encodeToJsonElement(toDto())
    is ElectricityWishes -> NegotiatorJson.encodeToJsonElement(toDto())
    is GasWishes -> NegotiatorJson.encodeToJsonElement(toDto())
}

private fun TelecomWishesDto.toDomain() = TelecomWishes(
    fiberMbps = fiberMbps,
    mobileLines = mobileLines,
    mobileData = when (mobileData) {
        "20gb" -> MobileData.Gb20
        "unlimited" -> MobileData.Unlimited
        else -> throw IllegalArgumentException("Unknown mobile_data: $mobileData")
    },
    tv = when (tv) {
        "none" -> TvPackage.None
        "series" -> TvPackage.Series
        "football" -> TvPackage.Football
        "full" -> TvPackage.Full
        else -> throw IllegalArgumentException("Unknown tv: $tv")
    },
    maxPermanenceMonths = maxPermanenceMonths,
    maxMonthlyEur = maxMonthlyEur,
)

internal fun ElectricityWishesDto.toDomain(withGas: Boolean = false) =
    ElectricityWishes(renewableOnly, acceptIndexed, maxPermanenceMonths, adjustPower, withGas, consumptionMonths)

private fun GasWishesDto.toDomain() = GasWishes(acceptIndexed, maxPermanenceMonths)

private fun TelecomWishes.toDto() = TelecomWishesDto(
    fiberMbps = fiberMbps,
    mobileLines = mobileLines,
    mobileData = when (mobileData) {
        MobileData.Gb20 -> "20gb"
        MobileData.Unlimited -> "unlimited"
    },
    tv = when (tv) {
        TvPackage.None -> "none"
        TvPackage.Series -> "series"
        TvPackage.Football -> "football"
        TvPackage.Full -> "full"
    },
    maxPermanenceMonths = maxPermanenceMonths,
    maxMonthlyEur = maxMonthlyEur,
)

private fun ElectricityWishes.toDto() = ElectricityWishesDto(renewableOnly, acceptIndexed, maxPermanenceMonths, adjustPower, consumptionMonths)

private fun GasWishes.toDto() = GasWishesDto(acceptIndexed, maxPermanenceMonths)
