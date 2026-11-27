package com.equinox.negotiator.ui.preview

import androidx.compose.runtime.Composable
import androidx.compose.ui.tooling.preview.Preview
import com.equinox.negotiator.domain.HomeState
import com.equinox.negotiator.domain.Retry
import com.equinox.negotiator.ui.theme.NegotiatorTheme
import com.equinox.negotiator.ui.HomeActions
import com.equinox.negotiator.ui.HomeScreen

private const val PIXEL_10 = "spec:width=411dp,height=914dp,dpi=420"

@Composable
private fun Screen(state: HomeState, howItWorks: Boolean = false) {
    NegotiatorTheme { HomeScreen(state, HomeActions(), howItWorks) }
}

@Preview(name = "Home", device = PIXEL_10, showBackground = true)
@Composable
private fun HomePreview() = Screen(HomeState.Idle(SampleData.portfolio))

@Preview(name = "Home, sentence typed", device = PIXEL_10, showBackground = true)
@Composable
private fun HomeTextPreview() = Screen(HomeState.Idle(SampleData.portfolio, draft = SampleData.textSentence))

@Preview(name = "Home, the agent did not understand", device = PIXEL_10, showBackground = true)
@Composable
private fun HomeUnclearPreview() =
    Screen(HomeState.Idle(SampleData.portfolio, unclear = SampleData.unclearMessage, draft = SampleData.unclearSentence))

@Preview(name = "Home, how it works shown", device = PIXEL_10, showBackground = true)
@Composable
private fun HomeHowItWorksPreview() = Screen(HomeState.Idle(SampleData.portfolio), howItWorks = true)

@Preview(name = "Request, telecom", device = PIXEL_10, showBackground = true)
@Composable
private fun TelecomRequestPreview() =
    Screen(HomeState.Requesting(SampleData.portfolio, SampleData.telecom, SampleData.scenarioAWishes))

@Preview(name = "Request, electricity", device = PIXEL_10, showBackground = true)
@Composable
private fun ElectricityRequestPreview() =
    Screen(HomeState.Requesting(SampleData.portfolio, SampleData.electricity, SampleData.electricityWishes))

@Preview(name = "Request, gas", device = PIXEL_10, showBackground = true)
@Composable
private fun GasRequestPreview() = Screen(HomeState.Requesting(SampleData.portfolio, SampleData.gas, SampleData.gasWishes))

@Preview(name = "Request, energy", device = PIXEL_10, showBackground = true)
@Composable
private fun EnergyRequestPreview() = Screen(HomeState.Requesting(SampleData.portfolio, SampleData.gas, SampleData.energyWishes))

@Preview(name = "Working", device = PIXEL_10, showBackground = true)
@Composable
private fun WorkingPreview() =
    Screen(HomeState.Working(SampleData.telecomAsk, "1 Gb · 3 líneas ilimitadas · TV con series", SampleData.steps))

@Preview(name = "Working, from text before the service is known", device = PIXEL_10, showBackground = true)
@Composable
private fun WorkingTextPreview() = Screen(HomeState.Working(SampleData.textAsk))

@Preview(name = "Proposal, telecom", device = PIXEL_10, showBackground = true)
@Composable
private fun TelecomProposalPreview() = Screen(HomeState.Reviewing(SampleData.proposal, SampleData.telecomAsk))

@Preview(name = "Proposal, electricity", device = PIXEL_10, showBackground = true)
@Composable
private fun ElectricityProposalPreview() = Screen(HomeState.Reviewing(SampleData.electricityProposal, SampleData.electricityAsk))

@Preview(name = "Proposal, energy split", device = PIXEL_10, showBackground = true)
@Composable
private fun EnergyProposalPreview() = Screen(HomeState.Reviewing(SampleData.energyProposal, SampleData.energyAsk))

@Preview(name = "Proposal, energy pack", device = PIXEL_10, showBackground = true)
@Composable
private fun PackProposalPreview() = Screen(HomeState.Reviewing(SampleData.packProposal, SampleData.energyAsk))

@Preview(name = "Proposal, keep", device = PIXEL_10, showBackground = true)
@Composable
private fun KeepProposalPreview() = Screen(HomeState.Reviewing(SampleData.keepProposal, SampleData.energyAsk))

@Preview(name = "Home, change done", device = PIXEL_10, showBackground = true)
@Composable
private fun ChangedPreview() = Screen(HomeState.Idle(SampleData.portfolioAfterAuthorize, changed = true))

@Preview(name = "Error", device = PIXEL_10, showBackground = true)
@Composable
private fun ErrorPreview() = Screen(
    HomeState.Failed("El agente no ha podido terminar. Vuelve a intentarlo.", Retry.PursueGoal(SampleData.telecomAsk)),
)
