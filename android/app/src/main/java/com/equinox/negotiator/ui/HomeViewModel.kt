package com.equinox.negotiator.ui

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import androidx.lifecycle.viewmodel.initializer
import androidx.lifecycle.viewmodel.viewModelFactory
import com.equinox.negotiator.domain.AgentEvent
import com.equinox.negotiator.domain.Ask
import com.equinox.negotiator.domain.DashboardView
import com.equinox.negotiator.domain.NegotiatorException
import com.equinox.negotiator.domain.NegotiatorGateway
import com.equinox.negotiator.domain.HomeState
import com.equinox.negotiator.domain.ProposalKind
import com.equinox.negotiator.domain.Retry
import com.equinox.negotiator.domain.Service
import com.equinox.negotiator.domain.Wishes
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

class HomeViewModel(private val gateway: NegotiatorGateway) : ViewModel() {

    private val _state = MutableStateFlow<HomeState>(HomeState.Loading)
    val state: StateFlow<HomeState> = _state.asStateFlow()

    private val _howItWorks = MutableStateFlow(false)

    /** Whether the projected dashboard shows "Cómo funciona" (the "?" button is active). */
    val howItWorks: StateFlow<Boolean> = _howItWorks.asStateFlow()

    /** The one operation in flight; a new one cancels it. */
    private var job: Job? = null

    init {
        loadServices()
    }

    /** The "?" button: switches the projected dashboard between "Cómo funciona" and the market. */
    fun toggleHowItWorks() {
        val show = !_howItWorks.value
        _howItWorks.value = show
        viewModelScope.launch {
            try {
                gateway.showScreen(if (show) DashboardView.HowItWorks else DashboardView.Market)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                // Best effort: the projected screen is not the holder's concern.
            }
        }
    }

    /** Opens the request screen of [service], prefilled with its wishes. */
    fun openRequest(service: Service) {
        val idle = _state.value as? HomeState.Idle ?: return
        val wishes = service.wishes ?: return
        val requesting = HomeState.Requesting(idle.portfolio, service, wishes)
        _state.value = if (idle.portfolio.energy?.togetherByDefault == true) requesting.together(true) else requesting
    }

    /** The switch "Negociar luz y gas juntos". */
    fun setTogether(on: Boolean) {
        _state.update { if (it is HomeState.Requesting) it.together(on) else it }
    }

    fun editWishes(wishes: Wishes) {
        _state.update { if (it is HomeState.Requesting) it.copy(wishes = wishes) else it }
    }

    /** Back from the request screen to the services. */
    fun back() {
        _state.update { if (it is HomeState.Requesting) HomeState.Idle(it.portfolio) else it }
    }

    /** "Negociar": sends the wishes as edited in the form. */
    fun negotiate() {
        val requesting = _state.value as? HomeState.Requesting ?: return
        if (requesting.wishes.isEmpty) return
        pursueGoal(Ask.Form(requesting), goalId = null)
    }

    /** Sends a free sentence from home; the agent chooses the service and translates it into wishes. */
    fun sendText(text: String) {
        val idle = _state.value as? HomeState.Idle ?: return
        if (text.isBlank()) return
        pursueGoal(Ask.Text(idle.portfolio, text.trim()), goalId = null)
    }

    /**
     * From the proposal back to the form with what was asked (after a sentence, the form of the service the agent
     * chose); nothing is contracted. The form opens at once.
     */
    fun changeRequest() {
        val reviewing = _state.value as? HomeState.Reviewing ?: return
        if (reviewing.authorizing) return
        _state.value = reviewing.ask.reopened()
        discardInBackground(reviewing.proposal.id)
    }

    /** Lets the service (and its dashboard) know the proposal was left; its outcome never reaches the holder. */
    private fun discardInBackground(proposalId: String) {
        viewModelScope.launch {
            try {
                gateway.discard(proposalId)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                // Best effort: a failed discard changes nothing for the holder.
            }
        }
    }

    /** Executes the proposal under review; nothing changes before this call. */
    fun authorize() {
        val reviewing = _state.value as? HomeState.Reviewing ?: return
        // The service answers 409 to a keep proposal: it is never offered, so never sent.
        if (reviewing.authorizing || reviewing.proposal.kind == ProposalKind.Keep) return
        authorize(reviewing)
    }

    /** Back to the initial state of the demo, from any state. */
    fun reset() = launch({ Retry.Reset }) {
        _howItWorks.value = false // the dashboard returns to the market by itself
        _state.value = HomeState.Loading
        gateway.reset()
        _state.value = HomeState.Idle(gateway.services())
    }

    fun retry() {
        when (val action = (_state.value as? HomeState.Failed)?.retry ?: return) {
            Retry.LoadServices -> loadServices()
            Retry.Reset -> reset()
            is Retry.PursueGoal -> pursueGoal(action.ask, action.goalId)
            is Retry.Authorize -> authorize(action.reviewing)
        }
    }

    private fun loadServices() = launch({ Retry.LoadServices }) {
        _state.value = HomeState.Loading
        _state.value = HomeState.Idle(gateway.services())
    }

    private fun pursueGoal(ask: Ask, goalId: String?) {
        var knownGoalId = goalId
        launch({ Retry.PursueGoal(ask, knownGoalId) }) {
            _howItWorks.value = false // the dashboard returns to the market by itself
            _state.value = HomeState.Working(ask)
            val id = knownGoalId ?: gateway.startGoal(ask.request).also { knownGoalId = it }
            gateway.events(id).collect { onEvent(ask, it) }
            // The stream closes after a proposal or an error; any other end is a cut connection.
            if (_state.value is HomeState.Working) throw NegotiatorException.Unreachable()
        }
    }

    /** Contracts the change and goes back to the services, which are now the new contracts. */
    private fun authorize(reviewing: HomeState.Reviewing) = launch({ Retry.Authorize(reviewing) }) {
        _state.value = reviewing.copy(authorizing = true)
        _state.value = HomeState.Idle(gateway.authorize(reviewing.proposal.id), changed = true)
    }

    private fun onEvent(ask: Ask, event: AgentEvent) {
        _state.update { current ->
            val working = current as? HomeState.Working
            when (event) {
                is AgentEvent.WishesUnderstood -> working?.copy(ask = working.ask.withUnderstood(event.wishes), summary = event.summary) ?: current
                is AgentEvent.Unclear -> if (working == null) current else working.ask.backHome(event.message)
                is AgentEvent.Step -> working?.copy(steps = working.steps + event.text) ?: current
                is AgentEvent.ProposalReady -> working?.let { HomeState.Reviewing(event.proposal, it.ask) } ?: current
                is AgentEvent.Failure -> HomeState.Failed(event.message, Retry.PursueGoal(ask))
            }
        }
    }

    /** Only a sentence needs interpreting; a filled form already is the wishes. */
    private fun Ask.withUnderstood(wishes: Wishes): Ask = if (this is Ask.Text) copy(understood = wishes) else this

    /** Home again after an `unclear` answer: the services the request started from, the message and the sentence to edit. */
    private fun Ask.backHome(message: String): HomeState = when (this) {
        is Ask.Text -> HomeState.Idle(portfolio, unclear = message, draft = text)
        is Ask.Form -> HomeState.Idle(form.portfolio, unclear = message)
    }

    private fun launch(retryOnFailure: () -> Retry, block: suspend () -> Unit) {
        job?.cancel()
        job = viewModelScope.launch {
            try {
                block()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                // An expired proposal cannot be retried: start over from the current services.
                val retry = if (e is NegotiatorException.ProposalGone) Retry.LoadServices else retryOnFailure()
                _state.value = HomeState.Failed(e.toUserMessage(), retry)
            }
        }
    }

    companion object {
        fun factory(gateway: NegotiatorGateway): ViewModelProvider.Factory = viewModelFactory {
            initializer { HomeViewModel(gateway) }
        }
    }
}
