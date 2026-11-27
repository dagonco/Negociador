package com.equinox.negotiator.domain

import kotlinx.coroutines.flow.Flow

/** What the app needs from the agent service. Failures surface as [NegotiatorException]. */
interface NegotiatorGateway {
    suspend fun services(): Portfolio

    /** Starts the agent on [request] and returns the id of the goal. */
    suspend fun startGoal(request: GoalRequest): String

    /** Progress of a goal; replays from the start and completes after a proposal, an error or an unclear event. */
    fun events(goalId: String): Flow<AgentEvent>

    /** Executes the change and returns the holder's services afterwards. */
    suspend fun authorize(proposalId: String): Portfolio

    /** Tells the service the holder left [proposalId] without authorizing it, so the dashboard can clear. Best effort. */
    suspend fun discard(proposalId: String)

    suspend fun reset()

    /** Switches the projected dashboard to [view]. Best effort. */
    suspend fun showScreen(view: DashboardView)
}

/** What the projected dashboard shows next to the phone. */
enum class DashboardView { Market, HowItWorks }

sealed class NegotiatorException(cause: Throwable? = null) : Exception(cause) {
    /** No answer from the service (network down, wrong port, stream cut). */
    class Unreachable(cause: Throwable? = null) : NegotiatorException(cause)

    /** The service refuses a new goal because another one is running (409). */
    class GoalAlreadyRunning : NegotiatorException()

    /** The proposal does not exist (404) or has expired (410). */
    class ProposalGone : NegotiatorException()

    class UnexpectedResponse(val status: Int) : NegotiatorException()
}
