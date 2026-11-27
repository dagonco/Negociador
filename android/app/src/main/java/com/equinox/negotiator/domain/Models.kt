package com.equinox.negotiator.domain

/** Models mirroring the server API. Texts arrive ready to display; the app only formats money. */

/** [Energy] is electricity and gas negotiated together: the kind of a negotiation or a proposal, never of a card. */
enum class ServiceKind { Electricity, Gas, Telecom, Energy }

data class Highlight(val label: String, val value: String)

/**
 * One stretch of the month-by-month price; months are counted from 1. The last period of a schedule is open
 * ([toMonth] null): it is the price that stays.
 */
data class PricePeriod(val fromMonth: Int, val toMonth: Int?, val monthlyEur: Double) {
    /** How many months the period lasts; null when it is open. */
    val months: Int? get() = toMonth?.let { it - fromMonth + 1 }
}

/** A contract the holder has (or had). [wishes] is absent in the `before` of a proposal. */
data class Service(
    val kind: ServiceKind,
    val company: String,
    val plan: String,
    val highlights: List<Highlight>,
    val monthlyEur: Double,
    /** Never empty: when it changes over time (after contracting a promotion) it has more than one period. */
    val monthlySchedule: List<PricePeriod>,
    val monthlyIsEstimate: Boolean,
    val permanenceNote: String?,
    val wishes: Wishes?,
    /** After contracting a pack, on both energy cards: "Pack Dúo: luz y gas con Falsesa". */
    val packNote: String? = null,
)

/** Electricity and gas negotiated together: the wishes to start from and whether the form defaults to it. */
data class Energy(val wishes: ElectricityWishes, val summary: String, val togetherByDefault: Boolean)

/** What the holder has: the cards in the order the service sends them, and the energy block when it sends one. */
data class Portfolio(val services: List<Service>, val energy: Energy? = null)

/** One of the two offers of a pack, contracted together or not at all. */
data class Pack(val id: String, val name: String)

/** A signed offer from a company. */
data class Offer(
    val id: String,
    val service: ServiceKind,
    val company: String,
    /** Ready to display, for example "Captación por portabilidad". */
    val kindLabel: String,
    val plan: String,
    val highlights: List<Highlight>,
    /** Never empty. */
    val monthlySchedule: List<PricePeriod>,
    val monthlyIsEstimate: Boolean,
    val permanenceMonths: Int,
    val oneOffEur: Double,
    val oneOffNote: String?,
    /** Cost of the first year: months 1 to 12 plus one-off costs. */
    val total12mEur: Double,
    /** ISO-8601 instant, as received. */
    val validUntil: String,
    val pack: Pack? = null,
)

data class Seal(val kind: String, val title: String, val detail: String)

/** What contracting each supply changes: electricity or gas for energy, the only service otherwise. */
data class Change(
    val service: ServiceKind,
    val before: Service,
    val after: Offer,
    /** Positive: the holder pays more the first year. Negative: a saving. */
    val difference12mEur: Double,
)

/**
 * [Split] is electricity and gas from separate offers; [Pack] one company's pack; [Retention] the current company's;
 * [Keep] means what the holder already has is the best for what they ask: nothing to authorize.
 */
enum class ProposalKind { Single, Split, Pack, Retention, Keep }

/** One change for a single service, one or two for energy (none for [ProposalKind.Keep]); the combined figures arrive ready. */
data class Proposal(
    val id: String,
    val service: ServiceKind,
    val wishesSummary: String,
    val kind: ProposalKind,
    /** "Luz con Repsmock y gas con Fakenosa"; for a single service the company and plan. */
    val title: String,
    val changes: List<Change>,
    /** Sums of the first-month prices of the changes; for one change, that change. */
    val beforeMonthlyEur: Double,
    val afterMonthlyEur: Double,
    val monthlyIsEstimate: Boolean,
    val beforeTotal12mEur: Double,
    val afterTotal12mEur: Double,
    /** Positive: the holder pays more the first year. Negative: a saving. */
    val difference12mEur: Double,
    /** Best pack against best split; null outside energy negotiations. */
    val contrast: String?,
    val why: String,
    /** One sentence on how the agent got there; always sent, may be blank only if the server misbehaves. */
    val negotiationNote: String,
    val seals: List<Seal>,
)

/** What the holder asks the agent to start with: the filled form of one service, or a free sentence (the agent chooses the service). */
sealed interface GoalRequest {
    data class Form(val wishes: Wishes) : GoalRequest {
        val service: ServiceKind get() = wishes.service
    }

    data class Text(val text: String) : GoalRequest
}

/** What the agent service tells the app while it works on a goal. */
sealed interface AgentEvent {
    /**
     * What is being negotiated; in text mode it arrives once the agent has understood the request. The service the
     * agent chose is [Wishes.service] of [wishes] (energy: the electricity shape with gas on).
     */
    data class WishesUnderstood(val wishes: Wishes, val summary: String) : AgentEvent

    /** The agent did not negotiate: it could not tell which service the holder meant. Ends the goal, like an error. */
    data class Unclear(val message: String) : AgentEvent
    data class Step(val text: String) : AgentEvent
    data class ProposalReady(val proposal: Proposal) : AgentEvent
    data class Failure(val message: String) : AgentEvent
}
