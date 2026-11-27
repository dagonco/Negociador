package com.equinox.negotiator

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import com.equinox.negotiator.domain.HomeState
import com.equinox.negotiator.domain.Retry
import com.equinox.negotiator.domain.Wishes
import com.equinox.negotiator.ui.theme.NegotiatorTheme
import com.equinox.negotiator.ui.HomeActions
import com.equinox.negotiator.ui.HomeScreen
import com.equinox.negotiator.ui.preview.SampleData

/**
 * Debug only. Shows one state with sample data so the UI can be reviewed on an emulator without the server:
 * `adb -s emulator-5554 shell am start -n com.equinox.negotiator/.StatePreviewActivity --es state NAME` with NAME one of
 * home, home_text (a sentence typed), home_unclear (the agent did not understand), telecom, electricity, electricity_3m (consumption of 3 months), gas, energy, working, working_text, proposal, electricity_proposal, energy_proposal (split, row A),
 * pack_proposal (row D), keep, changed (Home after authorizing), error; add `--ez how true` to start with the "?" button active (it also toggles on tap, without the server). The request screens are live: their controls (the switch "Negociar luz y gas juntos" too) edit the
 * wishes, so the interaction can be tried without the server.
 */
class StatePreviewActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val initial = previewState(intent.getStringExtra("state"))
        setContent {
            var state by remember { mutableStateOf(initial) }
            var howItWorks by remember { mutableStateOf(intent.getBooleanExtra("how", false)) }
            val actions = HomeActions(
                onEditWishes = { wishes: Wishes -> (state as? HomeState.Requesting)?.let { state = it.copy(wishes = wishes) } },
                onToggleHowItWorks = { howItWorks = !howItWorks },
                onSetTogether = { on -> (state as? HomeState.Requesting)?.let { state = it.together(on) } },
            )
            NegotiatorTheme { HomeScreen(state, actions, howItWorks) }
        }
    }

    private fun previewState(name: String?): HomeState = when (name) {
        "telecom" -> HomeState.Requesting(SampleData.portfolio, SampleData.telecom, SampleData.scenarioAWishes)
        "electricity" -> HomeState.Requesting(SampleData.portfolio, SampleData.electricity, SampleData.electricityWishes)
        "electricity_3m" -> HomeState.Requesting(SampleData.portfolio, SampleData.electricity, SampleData.electricityWishes.withConsumptionMonths(3))
        "gas" -> HomeState.Requesting(SampleData.portfolio, SampleData.gas, SampleData.gasWishes)
        "energy" -> HomeState.Requesting(SampleData.portfolio, SampleData.electricity, SampleData.energyWishes)
        "working" -> HomeState.Working(SampleData.telecomAsk, "1 Gb · 3 líneas ilimitadas · TV con series", SampleData.steps)
        "working_text" -> HomeState.Working(SampleData.textAsk)
        "proposal" -> HomeState.Reviewing(SampleData.proposal, SampleData.telecomAsk)
        "electricity_proposal" -> HomeState.Reviewing(SampleData.electricityProposal, SampleData.electricityAsk)
        "energy_proposal" -> HomeState.Reviewing(SampleData.energyProposal, SampleData.energyAsk)
        "pack_proposal" -> HomeState.Reviewing(SampleData.packProposal, SampleData.energyAsk)
        "keep" -> HomeState.Reviewing(SampleData.keepProposal, SampleData.energyAsk)
        "home_text" -> HomeState.Idle(SampleData.portfolio, draft = SampleData.textSentence)
        "home_unclear" -> HomeState.Idle(SampleData.portfolio, unclear = SampleData.unclearMessage, draft = SampleData.unclearSentence)
        "changed" -> HomeState.Idle(SampleData.portfolioAfterAuthorize, changed = true)
        "error" -> HomeState.Failed("El agente no ha podido terminar. Vuelve a intentarlo.", Retry.PursueGoal(SampleData.telecomAsk))
        else -> HomeState.Idle(SampleData.portfolio)
    }
}
