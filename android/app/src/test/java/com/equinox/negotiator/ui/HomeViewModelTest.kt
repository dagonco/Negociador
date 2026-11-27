package com.equinox.negotiator.ui

import com.equinox.negotiator.domain.AgentEvent
import com.equinox.negotiator.domain.Ask
import com.equinox.negotiator.domain.DashboardView
import com.equinox.negotiator.domain.ElectricityWishes
import com.equinox.negotiator.domain.GoalRequest
import com.equinox.negotiator.domain.NegotiatorException
import com.equinox.negotiator.domain.NegotiatorGateway
import com.equinox.negotiator.domain.HomeState
import com.equinox.negotiator.domain.Portfolio
import com.equinox.negotiator.domain.Proposal
import com.equinox.negotiator.domain.Retry
import com.equinox.negotiator.domain.ServiceKind
import com.equinox.negotiator.domain.TvPackage
import com.equinox.negotiator.ui.preview.SampleData
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.resetMain
import kotlinx.coroutines.test.setMain
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

private class FakeGateway : NegotiatorGateway {
    var portfolio: Portfolio = SampleData.portfolio
    var portfolioAfterAuthorize: Portfolio = SampleData.portfolioAfterAuthorize
    var failure: NegotiatorException? = null
    var events = Channel<AgentEvent>(Channel.UNLIMITED)
    val startedGoals = mutableListOf<GoalRequest>()
    val authorized = mutableListOf<String>()
    val discarded = mutableListOf<String>()
    var discardFailure: NegotiatorException? = null
    var resets = 0
    val shownScreens = mutableListOf<DashboardView>()
    var showScreenFailure: NegotiatorException? = null

    override suspend fun services(): Portfolio = portfolio.also { failure?.let { throw it } }

    override suspend fun startGoal(request: GoalRequest): String {
        failure?.let { throw it }
        startedGoals += request
        return "g-${startedGoals.size}"
    }

    override fun events(goalId: String): Flow<AgentEvent> = events.receiveAsFlow()

    override suspend fun authorize(proposalId: String): Portfolio {
        failure?.let { throw it }
        authorized += proposalId
        return portfolioAfterAuthorize
    }

    override suspend fun discard(proposalId: String) {
        discarded += proposalId
        discardFailure?.let { throw it }
    }

    override suspend fun showScreen(view: DashboardView) {
        shownScreens += view
        showScreenFailure?.let { throw it }
    }

    override suspend fun reset() {
        failure?.let { throw it }
        resets++
    }
}

@OptIn(ExperimentalCoroutinesApi::class)
class HomeViewModelTest {
    private val gateway = FakeGateway()
    private val telecom = SampleData.telecom
    private val formRequesting = HomeState.Requesting(SampleData.portfolio, telecom, SampleData.telecomWishes)
    private val formAsk = Ask.Form(formRequesting)

    @Before
    fun setUp() = Dispatchers.setMain(UnconfinedTestDispatcher())

    @After
    fun tearDown() = Dispatchers.resetMain()

    private fun viewModel() = HomeViewModel(gateway)

    /** A view model on the request screen of the telecom service. */
    private fun requesting(): HomeViewModel = viewModel().also { it.openRequest(telecom) }

    @Test
    fun `starts idle with the current services`() {
        assertEquals(HomeState.Idle(SampleData.portfolio), viewModel().state.value)
    }

    @Test
    fun `failing to load the services shows the error with a retry that loads them again`() {
        gateway.failure = NegotiatorException.Unreachable()
        val vm = viewModel()
        assertEquals(Retry.LoadServices, (vm.state.value as HomeState.Failed).retry)

        gateway.failure = null
        vm.retry()

        assertEquals(HomeState.Idle(SampleData.portfolio), vm.state.value)
    }

    @Test
    fun `opening a service shows its request prefilled with its wishes`() {
        val vm = viewModel()

        vm.openRequest(telecom)

        assertEquals(HomeState.Requesting(SampleData.portfolio, telecom, SampleData.telecomWishes), vm.state.value)
    }

    @Test
    fun `a service without wishes cannot be opened`() {
        val vm = viewModel()

        vm.openRequest(telecom.copy(wishes = null))

        assertEquals(HomeState.Idle(SampleData.portfolio), vm.state.value)
    }

    @Test
    fun `editing the wishes keeps the service and goes back without starting anything`() {
        val vm = requesting()
        val edited = SampleData.telecomWishes.withMobileLines(3).copy(tv = TvPackage.Series)

        vm.editWishes(edited)
        assertEquals(HomeState.Requesting(SampleData.portfolio, telecom, edited), vm.state.value)

        vm.back()
        assertEquals(HomeState.Idle(SampleData.portfolio), vm.state.value)
        assertTrue(gateway.startedGoals.isEmpty())
    }

    @Test
    fun `negotiating sends the edited wishes and works with a pending summary`() {
        val vm = requesting()
        val edited = SampleData.scenarioAWishes
        vm.editWishes(edited)

        vm.negotiate()

        assertEquals(listOf<GoalRequest>(GoalRequest.Form(edited)), gateway.startedGoals)
        assertEquals(HomeState.Working(Ask.Form(HomeState.Requesting(SampleData.portfolio, telecom, edited)), summary = null, steps = emptyList()), vm.state.value)
    }

    @Test
    fun `an empty telecom form is not sent`() {
        val vm = requesting()
        vm.editWishes(SampleData.telecomWishes.copy(fiberMbps = 0, mobileLines = 0, tv = TvPackage.None))

        vm.negotiate()

        assertTrue(gateway.startedGoals.isEmpty())
        assertTrue(vm.state.value is HomeState.Requesting)
    }

    @Test
    fun `form mode shows the summary of the wishes event and then the steps`() {
        val vm = requesting()
        vm.negotiate()

        gateway.events.trySend(AgentEvent.WishesUnderstood(SampleData.telecomWishes, "1 Gb · 2 líneas ilimitadas"))
        gateway.events.trySend(AgentEvent.Step("uno"))
        gateway.events.trySend(AgentEvent.Step("dos"))

        assertEquals(
            HomeState.Working(formAsk, "1 Gb · 2 líneas ilimitadas", listOf("uno", "dos")),
            vm.state.value,
        )
    }

    @Test
    fun `text from home is sent without a service and waits for the wishes event`() {
        val vm = viewModel()
        val textAsk = Ask.Text(SampleData.portfolio, "quita una línea y pon el fútbol")

        vm.sendText("  quita una línea y pon el fútbol ")

        assertEquals(listOf<GoalRequest>(GoalRequest.Text("quita una línea y pon el fútbol")), gateway.startedGoals)
        assertEquals(HomeState.Working(textAsk), vm.state.value)

        gateway.events.trySend(AgentEvent.Step("Leo lo que pides."))
        gateway.events.trySend(AgentEvent.WishesUnderstood(SampleData.scenarioAWishes, "1 Gb · 1 línea ilimitada · TV con fútbol"))

        assertEquals(
            HomeState.Working(
                textAsk.copy(understood = SampleData.scenarioAWishes),
                "1 Gb · 1 línea ilimitada · TV con fútbol",
                listOf("Leo lo que pides."),
            ),
            vm.state.value,
        )
    }

    @Test
    fun `the wishes event tells which service the agent chose`() {
        val vm = viewModel()
        vm.sendText("bájame la luz")

        gateway.events.trySend(AgentEvent.WishesUnderstood(SampleData.electricityWishes, "Luz · precio fijo"))
        gateway.events.trySend(AgentEvent.ProposalReady(SampleData.electricityProposal))
        gateway.events.close()

        val reviewing = vm.state.value as HomeState.Reviewing
        assertEquals(SampleData.electricityWishes, (reviewing.ask as Ask.Text).understood)
    }

    @Test
    fun `a sentence is ignored outside home and when blank`() {
        val vm = viewModel()
        vm.sendText("   ")
        assertTrue(gateway.startedGoals.isEmpty())

        vm.openRequest(telecom)
        vm.sendText("otra cosa")
        assertTrue(gateway.startedGoals.isEmpty())
        assertEquals(formRequesting, vm.state.value)
    }

    @Test
    fun `unclear returns home with the sentence kept and the message`() {
        val vm = viewModel()
        vm.sendText("hazme un favor")
        gateway.events.trySend(AgentEvent.Step("Leo lo que pides."))
        gateway.events.trySend(AgentEvent.Unclear(UNCLEAR))
        gateway.events.close()

        assertEquals(HomeState.Idle(SampleData.portfolio, unclear = UNCLEAR, draft = "hazme un favor"), vm.state.value)
    }

    @Test
    fun `sending again after unclear clears the message`() {
        val vm = viewModel()
        vm.sendText("hazme un favor")
        gateway.events.trySend(AgentEvent.Unclear(UNCLEAR))
        gateway.events.close()
        gateway.events = Channel(Channel.UNLIMITED)

        vm.sendText("bájame la luz")

        assertEquals(HomeState.Working(Ask.Text(SampleData.portfolio, "bájame la luz")), vm.state.value)
        assertEquals(2, gateway.startedGoals.size)
    }

    @Test
    fun `opening a service after unclear drops the message`() {
        val vm = viewModel()
        vm.sendText("hazme un favor")
        gateway.events.trySend(AgentEvent.Unclear(UNCLEAR))
        gateway.events.close()

        vm.openRequest(telecom)
        vm.back()

        assertEquals(HomeState.Idle(SampleData.portfolio), vm.state.value)
    }

    @Test
    fun `a proposal event moves to reviewing and nothing is authorized yet`() {
        val vm = requesting()
        vm.negotiate()

        gateway.events.trySend(AgentEvent.ProposalReady(SampleData.proposal))
        gateway.events.close()

        assertEquals(HomeState.Reviewing(SampleData.proposal, formAsk), vm.state.value)
        assertTrue(gateway.authorized.isEmpty())
    }

    @Test
    fun `authorizing executes the proposal and shows the updated services`() {
        val vm = requesting()
        vm.negotiate()
        gateway.events.trySend(AgentEvent.ProposalReady(SampleData.proposal))
        gateway.events.close()

        vm.authorize()

        assertEquals(listOf("p-7"), gateway.authorized)
        assertEquals(HomeState.Idle(gateway.portfolioAfterAuthorize, changed = true), vm.state.value)
    }

    private fun HomeViewModel.proposalFor(proposal: Proposal = SampleData.proposal) {
        negotiate()
        gateway.events.trySend(AgentEvent.ProposalReady(proposal))
        gateway.events.close()
    }

    @Test
    fun `changing the request from a form proposal goes back to the same form and contracts nothing`() {
        val vm = requesting()
        val edited = SampleData.scenarioAWishes
        vm.editWishes(edited)
        vm.proposalFor()

        vm.changeRequest()

        assertEquals(HomeState.Requesting(SampleData.portfolio, telecom, edited), vm.state.value)
        assertTrue(gateway.authorized.isEmpty())
    }

    @Test
    fun `changing the request discards the proposal in the background and opens the form`() {
        val vm = requesting()
        vm.proposalFor()

        vm.changeRequest()

        assertEquals(listOf("p-7"), gateway.discarded)
        assertTrue(vm.state.value is HomeState.Requesting)
    }

    @Test
    fun `a failing discard is ignored and the form still opens`() {
        val vm = requesting()
        vm.proposalFor()
        gateway.discardFailure = NegotiatorException.UnexpectedResponse(409)

        vm.changeRequest()

        assertEquals(listOf("p-7"), gateway.discarded)
        assertTrue(vm.state.value is HomeState.Requesting)
    }

    @Test
    fun `a keep proposal is discarded too`() {
        val vm = requesting()
        vm.proposalFor(SampleData.keepProposal)

        vm.changeRequest()

        assertEquals(listOf("p-41"), gateway.discarded)
    }

    @Test
    fun `nothing is discarded outside the proposal`() {
        val vm = requesting()

        vm.changeRequest()

        assertTrue(gateway.discarded.isEmpty())
    }

    /** Home, a sentence, the agent understands [wishes] and proposes [proposal]. */
    private fun textProposal(wishes: com.equinox.negotiator.domain.Wishes, proposal: Proposal): HomeViewModel {
        val vm = viewModel()
        vm.sendText("lo que sea")
        gateway.events.trySend(AgentEvent.WishesUnderstood(wishes, "resumen"))
        gateway.events.trySend(AgentEvent.ProposalReady(proposal))
        gateway.events.close()
        return vm
    }

    @Test
    fun `changing the request after free text opens the form of the service the agent chose`() {
        val vm = textProposal(SampleData.scenarioAWishes, SampleData.proposal)

        vm.changeRequest()

        assertEquals(HomeState.Requesting(SampleData.portfolio, telecom, SampleData.scenarioAWishes), vm.state.value)
    }

    @Test
    fun `the reopened form follows the chosen service`() {
        val vm = textProposal(SampleData.gasWishes, SampleData.electricityProposal)

        vm.changeRequest()

        val form = vm.state.value as HomeState.Requesting
        assertEquals(SampleData.gas, form.service)
        assertEquals(SampleData.gasWishes, form.wishes)
        assertFalse(form.together)
    }

    @Test
    fun `changing the request after free text for energy opens electricity with the switch on`() {
        val understood = ElectricityWishes(
            renewableOnly = true,
            acceptIndexed = false,
            maxPermanenceMonths = 0,
            adjustPower = false,
            withGas = true,
        )
        val vm = textProposal(understood, SampleData.energyProposal)

        vm.changeRequest()

        val form = vm.state.value as HomeState.Requesting
        assertTrue(form.together)
        assertTrue(form.canNegotiateTogether)
        assertEquals(understood, form.wishes)
        assertEquals(SampleData.electricity, form.service)
    }

    @Test
    fun `changing the request after free text keeps the consumption window the agent understood`() {
        val understood = SampleData.electricityWishes.copy(consumptionMonths = 4)
        val vm = textProposal(understood, SampleData.electricityProposal)

        vm.changeRequest()

        val form = vm.state.value as HomeState.Requesting
        assertEquals(4, (form.wishes as ElectricityWishes).consumptionMonths)
        assertEquals(understood, form.wishes)
    }

    @Test
    fun `the electricity form sends the consumption window the holder picked`() {
        val vm = openRequest(SampleData.electricity)
        val edited = SampleData.electricityWishes.withConsumptionMonths(3)
        vm.editWishes(edited)

        vm.negotiate()

        assertEquals(listOf<GoalRequest>(GoalRequest.Form(edited)), gateway.startedGoals)
        assertEquals(3, ((gateway.startedGoals.single() as GoalRequest.Form).wishes as ElectricityWishes).consumptionMonths)
    }

    @Test
    fun `back from the reopened form goes home`() {
        val vm = textProposal(SampleData.scenarioAWishes, SampleData.proposal)
        vm.changeRequest()

        vm.back()

        assertEquals(HomeState.Idle(SampleData.portfolio), vm.state.value)
    }

    @Test
    fun `changing the request keeps the together switch`() {
        val vm = openRequest(SampleData.gas)
        vm.setTogether(true)
        vm.proposalFor(SampleData.energyProposal)

        vm.changeRequest()

        val form = vm.state.value as HomeState.Requesting
        assertTrue(form.together)
        assertEquals(SampleData.energyWishes, form.wishes)
        assertEquals(SampleData.gas, form.service)
    }

    @Test
    fun `changing the request is ignored outside the proposal`() {
        val vm = requesting()

        vm.changeRequest()

        assertEquals(formRequesting, vm.state.value)
    }

    @Test
    fun `a keep proposal is never authorized and changing the request goes back to the form`() {
        val vm = openRequest(SampleData.gas)
        vm.setTogether(true)
        vm.proposalFor(SampleData.keepProposal)

        vm.authorize()

        assertTrue(gateway.authorized.isEmpty())
        assertTrue(vm.state.value is HomeState.Reviewing)

        vm.changeRequest()

        val form = vm.state.value as HomeState.Requesting
        assertEquals(SampleData.energyWishes, form.wishes)
        assertEquals(SampleData.gas, form.service)
    }

    @Test
    fun `authorizing lands on the services with the notice and the new contracts`() {
        val vm = requesting()
        vm.proposalFor()

        vm.authorize()

        val idle = vm.state.value as HomeState.Idle
        assertTrue(idle.changed)
        assertEquals(gateway.portfolioAfterAuthorize, idle.portfolio)
    }

    @Test
    fun `the notice goes away with the next action`() {
        val vm = requesting()
        vm.proposalFor()
        vm.authorize()

        vm.openRequest(SampleData.servicesAfterAuthorize.last())
        vm.back()

        assertEquals(HomeState.Idle(gateway.portfolioAfterAuthorize, changed = false), vm.state.value)
    }

    @Test
    fun `after authorizing a new negotiation starts from the new contract`() {
        val vm = requesting()
        vm.proposalFor()
        vm.authorize()
        val contracted = gateway.portfolioAfterAuthorize.services.last()

        gateway.events = Channel(Channel.UNLIMITED) // the service opens a new stream for the new goal
        vm.openRequest(contracted)
        assertEquals(contracted.wishes, (vm.state.value as HomeState.Requesting).wishes)
        vm.negotiate()
        gateway.events.trySend(AgentEvent.ProposalReady(SampleData.proposal))

        assertTrue(vm.state.value is HomeState.Reviewing)
        assertEquals(2, gateway.startedGoals.size)
        assertEquals(GoalRequest.Form(contracted.wishes!!), gateway.startedGoals.last())
    }

    @Test
    fun `an error event shows the message and retrying starts the same request again`() {
        val vm = requesting()
        vm.negotiate()

        gateway.events.trySend(AgentEvent.Failure("El agente no ha podido terminar."))
        gateway.events.close()

        assertEquals(
            HomeState.Failed("El agente no ha podido terminar.", Retry.PursueGoal(formAsk)),
            vm.state.value,
        )
    }

    @Test
    fun `a goal refused with 409 explains it and keeps the request to retry`() {
        val vm = requesting()
        gateway.failure = NegotiatorException.GoalAlreadyRunning()

        vm.negotiate()

        val failed = vm.state.value as HomeState.Failed
        assertEquals(NegotiatorException.GoalAlreadyRunning().toUserMessage(), failed.message)
        assertEquals(Retry.PursueGoal(formAsk), failed.retry)
    }

    @Test
    fun `a stream that ends without a result fails and retry follows the same goal`() {
        val vm = requesting()
        vm.negotiate()

        gateway.events.close()

        val failed = vm.state.value as HomeState.Failed
        assertEquals(Retry.PursueGoal(formAsk, goalId = "g-1"), failed.retry)
        assertEquals(1, gateway.startedGoals.size)
    }

    @Test
    fun `an expired proposal fails with a retry that reloads the services`() {
        val vm = requesting()
        vm.negotiate()
        gateway.events.trySend(AgentEvent.ProposalReady(SampleData.proposal))
        gateway.events.close()
        gateway.failure = NegotiatorException.ProposalGone()

        vm.authorize()

        assertEquals(Retry.LoadServices, (vm.state.value as HomeState.Failed).retry)
    }

    @Test
    fun `a failed authorization can be retried`() {
        val vm = requesting()
        vm.negotiate()
        gateway.events.trySend(AgentEvent.ProposalReady(SampleData.proposal))
        gateway.events.close()
        gateway.failure = NegotiatorException.Unreachable()
        vm.authorize()
        assertEquals(Retry.Authorize(HomeState.Reviewing(SampleData.proposal, formAsk)), (vm.state.value as HomeState.Failed).retry)

        gateway.failure = null
        vm.retry()

        assertEquals(HomeState.Idle(gateway.portfolioAfterAuthorize, changed = true), vm.state.value)
    }

    @Test
    fun `reset from any state returns to idle with fresh services`() {
        val vm = requesting()
        vm.negotiate()
        gateway.events.trySend(AgentEvent.Step("uno"))

        vm.reset()

        assertEquals(1, gateway.resets)
        assertEquals(HomeState.Idle(SampleData.portfolio), vm.state.value)
    }

    @Test
    fun `reset also works from the request screen`() {
        val vm = requesting()

        vm.reset()

        assertEquals(HomeState.Idle(SampleData.portfolio), vm.state.value)
    }

    @Test
    fun `a request is ignored while the screen is not requesting`() {
        val vm = requesting()
        vm.negotiate()

        vm.negotiate()
        vm.sendText("otra cosa")

        assertEquals(1, gateway.startedGoals.size)
        assertTrue(vm.state.value is HomeState.Working)
    }

    private companion object {
        const val UNCLEAR = "No sé qué servicio quieres negociar. Dime uno cada vez, por ejemplo «bájame la luz»."
    }

    private fun openRequest(service: com.equinox.negotiator.domain.Service, portfolio: Portfolio = SampleData.portfolio): HomeViewModel {
        gateway.portfolio = portfolio
        return viewModel().also { it.openRequest(service) }
    }

    private val togetherByDefault = SampleData.portfolio.copy(energy = SampleData.energy.copy(togetherByDefault = true))

    @Test
    fun `gas opens its own form, with the switch off by default`() {
        val vm = openRequest(SampleData.gas)

        assertEquals(SampleData.gasWishes, (vm.state.value as HomeState.Requesting).wishes)
        assertTrue((vm.state.value as HomeState.Requesting).canNegotiateTogether)
        assertFalse((vm.state.value as HomeState.Requesting).together)
    }

    @Test
    fun `telecom has no switch`() {
        assertFalse((requesting().state.value as HomeState.Requesting).canNegotiateTogether)
    }

    @Test
    fun `without the energy block there is no switch`() {
        val vm = openRequest(SampleData.electricity, SampleData.portfolio.copy(energy = null))

        assertFalse((vm.state.value as HomeState.Requesting).canNegotiateTogether)
    }

    @Test
    fun `the switch defaults to together_by_default and opens with the energy wishes`() {
        val vm = openRequest(SampleData.electricity, togetherByDefault)

        val state = vm.state.value as HomeState.Requesting
        assertTrue(state.together)
        assertEquals(SampleData.energyWishes, state.wishes)
    }

    @Test
    fun `the switch swaps the form of the card for the energy wishes and back`() {
        val vm = openRequest(SampleData.gas)

        vm.setTogether(true)
        assertEquals(SampleData.energyWishes, (vm.state.value as HomeState.Requesting).wishes)

        vm.setTogether(false)
        assertEquals(SampleData.gasWishes, (vm.state.value as HomeState.Requesting).wishes)
    }

    @Test
    fun `negotiating together sends the energy wishes as edited`() {
        val vm = openRequest(SampleData.gas)
        vm.setTogether(true)
        val edited = SampleData.energyWishes.withMaxPermanence(0)
        vm.editWishes(edited)

        vm.negotiate()

        assertEquals(listOf<GoalRequest>(GoalRequest.Form(edited)), gateway.startedGoals)
        assertEquals(ServiceKind.Energy, (gateway.startedGoals.single() as GoalRequest.Form).service)
    }

    @Test
    fun `gas alone sends its own wishes and its own service`() {
        val vm = openRequest(SampleData.gas)

        vm.negotiate()
        assertEquals(listOf<GoalRequest>(GoalRequest.Form(SampleData.gasWishes)), gateway.startedGoals)
    }

    @Test
    fun `an energy proposal is reviewed and authorized with one call`() {
        val vm = openRequest(SampleData.gas)
        vm.setTogether(true)
        vm.negotiate()
        gateway.events.trySend(AgentEvent.ProposalReady(SampleData.energyProposal))
        gateway.events.close()
        assertEquals(HomeState.Reviewing(SampleData.energyProposal, (vm.state.value as HomeState.Reviewing).ask), vm.state.value)

        vm.authorize()

        assertEquals(listOf("p-40"), gateway.authorized)
    }

    @Test
    fun `the help button shows how it works and then the market again`() {
        val vm = viewModel()

        vm.toggleHowItWorks()
        assertTrue(vm.howItWorks.value)
        vm.toggleHowItWorks()
        assertFalse(vm.howItWorks.value)

        assertEquals(listOf(DashboardView.HowItWorks, DashboardView.Market), gateway.shownScreens)
    }

    @Test
    fun `a failure of the help button is ignored`() {
        gateway.showScreenFailure = NegotiatorException.Unreachable()
        val vm = viewModel()

        vm.toggleHowItWorks()

        assertTrue(vm.howItWorks.value)
        assertEquals(HomeState.Idle(SampleData.portfolio), vm.state.value)
    }

    @Test
    fun `negotiating turns the help button off without calling the service`() {
        val vm = requesting()
        vm.toggleHowItWorks()

        vm.negotiate()

        assertFalse(vm.howItWorks.value)
        assertEquals(listOf(DashboardView.HowItWorks), gateway.shownScreens)
    }

    @Test
    fun `sending a sentence turns the help button off without calling the service`() {
        val vm = viewModel()
        vm.toggleHowItWorks()

        vm.sendText("quita una línea")

        assertFalse(vm.howItWorks.value)
        assertEquals(listOf(DashboardView.HowItWorks), gateway.shownScreens)
    }

    @Test
    fun `reset turns the help button off without calling the service`() {
        val vm = viewModel()
        vm.toggleHowItWorks()

        vm.reset()

        assertFalse(vm.howItWorks.value)
        assertEquals(listOf(DashboardView.HowItWorks), gateway.shownScreens)
    }
}
