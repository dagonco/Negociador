package com.equinox.negotiator.domain

/** The single screen's state. */
sealed interface HomeState {
    /** First load of the services. */
    data object Loading : HomeState

    /**
     * [changed]: the holder has just authorized a change, so the services shown are the new contracts.
     * [unclear]: the agent could not tell which service the last sentence meant (its message); [draft] is that sentence,
     * to show again in the composer.
     */
    data class Idle(
        val portfolio: Portfolio,
        val changed: Boolean = false,
        val unclear: String? = null,
        val draft: String = "",
    ) : HomeState

    /** The holder edits what they want for [service]; [portfolio] is kept to go back. */
    data class Requesting(val portfolio: Portfolio, val service: Service, val wishes: Wishes) : HomeState {
        /** Electricity and gas can be negotiated together when the service sends the energy block. */
        val canNegotiateTogether: Boolean
            get() = portfolio.energy != null && service.kind in setOf(ServiceKind.Electricity, ServiceKind.Gas)

        val together: Boolean get() = wishes.service == ServiceKind.Energy

        /** On: the energy wishes; off: those of the card. Each side starts from its defaults. */
        fun together(on: Boolean): Requesting {
            val energy = portfolio.energy ?: return this
            if (!canNegotiateTogether || on == together) return this
            return copy(wishes = if (on) energy.wishes else service.wishes ?: wishes)
        }
    }

    /** [summary] is what is being negotiated, once the service has said it; steps in arrival order, newest last. */
    data class Working(val ask: Ask, val summary: String? = null, val steps: List<String> = emptyList()) : HomeState {
        val request: GoalRequest get() = ask.request
    }

    /** The agent's proposal; [ask] is what led to it, to go back to the form and change it. */
    data class Reviewing(val proposal: Proposal, val ask: Ask, val authorizing: Boolean = false) : HomeState

    data class Failed(val message: String, val retry: Retry) : HomeState
}

/**
 * What the holder asked, kept from the request to the proposal: the form of one service as it was left, or a free
 * sentence sent from home, whose service the agent chooses.
 */
sealed interface Ask {
    val request: GoalRequest

    /** The form, kept to go back to it. */
    data class Form(val form: HomeState.Requesting) : Ask {
        override val request: GoalRequest get() = GoalRequest.Form(form.wishes)
    }

    /** The sentence, with the services it was sent from; [understood] holds the wishes the agent read from it. */
    data class Text(val portfolio: Portfolio, val text: String, val understood: Wishes? = null) : Ask {
        override val request: GoalRequest get() = GoalRequest.Text(text)
    }

    /**
     * Where "Cambiar lo que pido" goes: the form, or for a sentence the form of the service the agent chose, with the
     * wishes it understood (energy opens the electricity card with the switch on). Home when the agent never said.
     */
    fun reopened(): HomeState = when (this) {
        is Form -> form
        is Text -> understood?.let { requestingFor(portfolio, it) } ?: HomeState.Idle(portfolio, draft = text)
    }
}

/** The form of the card that [wishes] belong to; null when the holder has no such service. */
private fun requestingFor(portfolio: Portfolio, wishes: Wishes): HomeState? {
    val card = when (wishes.service) {
        ServiceKind.Energy -> portfolio.services.firstOrNull { it.kind == ServiceKind.Electricity }
            ?: portfolio.services.firstOrNull { it.kind == ServiceKind.Gas }
        else -> portfolio.services.firstOrNull { it.kind == wishes.service }
    } ?: return null
    return HomeState.Requesting(portfolio, card, wishes)
}

/** What the retry button of [HomeState.Failed] does. */
sealed interface Retry {
    data object LoadServices : Retry
    data object Reset : Retry

    /** Starts the request, or follows it again when [goalId] is known (the service replays its events). */
    data class PursueGoal(val ask: Ask, val goalId: String? = null) : Retry
    data class Authorize(val reviewing: HomeState.Reviewing) : Retry
}
