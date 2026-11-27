package com.equinox.negotiator.data

import com.equinox.negotiator.domain.Change
import com.equinox.negotiator.domain.Energy
import com.equinox.negotiator.domain.GoalRequest
import com.equinox.negotiator.domain.Highlight
import com.equinox.negotiator.domain.Offer
import com.equinox.negotiator.domain.Pack
import com.equinox.negotiator.domain.PricePeriod
import com.equinox.negotiator.domain.Portfolio
import com.equinox.negotiator.domain.Proposal
import com.equinox.negotiator.domain.ProposalKind
import com.equinox.negotiator.domain.Seal
import com.equinox.negotiator.domain.Service
import com.equinox.negotiator.domain.ServiceKind
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** JSON shapes of the server API and their mapping to the domain. */

@Serializable
data class HighlightDto(val label: String, val value: String)

@Serializable
data class PricePeriodDto(
    @SerialName("from_month") val fromMonth: Int,
    /** Null in the last, open period. */
    @SerialName("to_month") val toMonth: Int? = null,
    @SerialName("monthly_eur") val monthlyEur: Double,
)

@Serializable
data class ServiceDto(
    val kind: String,
    val company: String,
    val plan: String,
    val highlights: List<HighlightDto> = emptyList(),
    @SerialName("monthly_eur") val monthlyEur: Double,
    /** Absent in the `before` of a proposal. */
    @SerialName("monthly_schedule") val monthlySchedule: List<PricePeriodDto> = emptyList(),
    @SerialName("monthly_is_estimate") val monthlyIsEstimate: Boolean = false,
    @SerialName("permanence_note") val permanenceNote: String? = null,
    /** Absent in the `before` of a proposal. */
    val wishes: JsonObject? = null,
    @SerialName("pack_note") val packNote: String? = null,
)

/** Electricity and gas negotiated together; its wishes have the electricity shape. */
@Serializable
data class EnergyDto(
    val wishes: ElectricityWishesDto,
    val summary: String,
    @SerialName("together_by_default") val togetherByDefault: Boolean,
)

@Serializable
data class ServicesResponseDto(val holder: String? = null, val services: List<ServiceDto>, val energy: EnergyDto? = null)

@Serializable
data class PackDto(val id: String, val name: String)

@Serializable
data class OfferDto(
    val id: String,
    val service: String,
    val company: String,
    val kind: String,
    @SerialName("kind_label") val kindLabel: String,
    val plan: String,
    val highlights: List<HighlightDto> = emptyList(),
    @SerialName("monthly_schedule") val monthlySchedule: List<PricePeriodDto>,
    @SerialName("monthly_is_estimate") val monthlyIsEstimate: Boolean = false,
    @SerialName("permanence_months") val permanenceMonths: Int,
    @SerialName("one_off_eur") val oneOffEur: Double = 0.0,
    @SerialName("one_off_note") val oneOffNote: String? = null,
    @SerialName("total_12m_eur") val total12mEur: Double,
    @SerialName("valid_until") val validUntil: String,
    val pack: PackDto? = null,
)

@Serializable
data class SealDto(val kind: String, val title: String, val detail: String)

@Serializable
data class ChangeDto(
    val service: String,
    val before: ServiceDto,
    val after: OfferDto,
    @SerialName("difference_12m_eur") val difference12mEur: Double,
)

@Serializable
data class ProposalDto(
    val id: String,
    val service: String,
    @SerialName("wishes_summary") val wishesSummary: String,
    val kind: String,
    val title: String,
    val changes: List<ChangeDto>,
    @SerialName("before_monthly_eur") val beforeMonthlyEur: Double,
    @SerialName("after_monthly_eur") val afterMonthlyEur: Double,
    @SerialName("monthly_is_estimate") val monthlyIsEstimate: Boolean = false,
    @SerialName("before_total_12m_eur") val beforeTotal12mEur: Double,
    @SerialName("after_total_12m_eur") val afterTotal12mEur: Double,
    @SerialName("difference_12m_eur") val difference12mEur: Double,
    val contrast: String? = null,
    val why: String,
    @SerialName("negotiation_note") val negotiationNote: String = "",
    val seals: List<SealDto>,
)

@Serializable
data class GoalResponseDto(@SerialName("goal_id") val goalId: String)

@Serializable
data class AuthorizeResponseDto(val status: String, val services: List<ServiceDto>, val energy: EnergyDto? = null)

@Serializable
data class WishesEventDto(val wishes: JsonObject, val summary: String, val service: String? = null)

@Serializable
data class UnclearEventDto(val message: String)

@Serializable
data class StepEventDto(val text: String)

@Serializable
data class ProposalEventDto(val proposal: ProposalDto)

@Serializable
data class ErrorEventDto(val message: String)

/** The body of POST /api/goals: `{"service", "wishes"}` for the form, `{"text"}` alone for free text (the agent chooses the service). */
fun GoalRequest.toRequestJson(): JsonObject = buildJsonObject {
    when (this@toRequestJson) {
        is GoalRequest.Form -> {
            put("service", service.wireName())
            put("wishes", wishes.toJson())
        }
        is GoalRequest.Text -> put("text", text)
    }
}

fun ServiceKind.wireName(): String = when (this) {
    ServiceKind.Electricity -> "electricity"
    ServiceKind.Gas -> "gas"
    ServiceKind.Telecom -> "telecom"
    ServiceKind.Energy -> "energy"
}

private fun String.toServiceKind(): ServiceKind =
    ServiceKind.entries.firstOrNull { it.wireName() == this } ?: throw IllegalArgumentException("Unknown service kind: $this")

private fun String.toProposalKind(): ProposalKind = when (this) {
    "single" -> ProposalKind.Single
    "split" -> ProposalKind.Split
    "pack" -> ProposalKind.Pack
    "retention" -> ProposalKind.Retention
    "keep" -> ProposalKind.Keep
    else -> throw IllegalArgumentException("Unknown proposal kind: $this")
}

private fun HighlightDto.toDomain() = Highlight(label, value)

private fun PricePeriodDto.toDomain() = PricePeriod(fromMonth, toMonth, monthlyEur)

fun ServiceDto.toDomain() = Service(
    kind = kind.toServiceKind(),
    company = company,
    plan = plan,
    highlights = highlights.map { it.toDomain() },
    monthlyEur = monthlyEur,
    // Without a schedule (the `before` of a proposal) the price is the same every month.
    monthlySchedule = monthlySchedule.map { it.toDomain() }.ifEmpty { listOf(PricePeriod(1, null, monthlyEur)) },
    monthlyIsEstimate = monthlyIsEstimate,
    permanenceNote = permanenceNote,
    wishes = wishes?.toWishes(),
    packNote = packNote,
)

private fun EnergyDto.toDomain() = Energy(wishes.toDomain(withGas = true), summary, togetherByDefault)

private fun toPortfolio(services: List<ServiceDto>, energy: EnergyDto?) = Portfolio(services.map { it.toDomain() }, energy?.toDomain())

fun ServicesResponseDto.toDomain() = toPortfolio(services, energy)

fun AuthorizeResponseDto.toDomain() = toPortfolio(services, energy)

fun OfferDto.toDomain(): Offer {
    require(monthlySchedule.isNotEmpty()) { "Offer $id has no monthly_schedule" }
    return Offer(
        id = id,
        service = service.toServiceKind(),
        company = company,
        kindLabel = kindLabel,
        plan = plan,
        highlights = highlights.map { it.toDomain() },
        monthlySchedule = monthlySchedule.map { it.toDomain() },
        monthlyIsEstimate = monthlyIsEstimate,
        permanenceMonths = permanenceMonths,
        oneOffEur = oneOffEur,
        oneOffNote = oneOffNote,
        total12mEur = total12mEur,
        validUntil = validUntil,
        pack = pack?.let { Pack(it.id, it.name) },
    )
}

private fun ChangeDto.toDomain() = Change(service.toServiceKind(), before.toDomain(), after.toDomain(), difference12mEur)

fun ProposalDto.toDomain(): Proposal {
    val kind = kind.toProposalKind()
    require(kind == ProposalKind.Keep || changes.isNotEmpty()) { "Proposal $id has no changes" }
    return Proposal(
        id = id,
        service = service.toServiceKind(),
        wishesSummary = wishesSummary,
        kind = kind,
        title = title,
        changes = changes.map { it.toDomain() },
        beforeMonthlyEur = beforeMonthlyEur,
        afterMonthlyEur = afterMonthlyEur,
        monthlyIsEstimate = monthlyIsEstimate,
        beforeTotal12mEur = beforeTotal12mEur,
        afterTotal12mEur = afterTotal12mEur,
        difference12mEur = difference12mEur,
        contrast = contrast,
        why = why,
        negotiationNote = negotiationNote,
        seals = seals.map { Seal(it.kind, it.title, it.detail) },
    )
}
