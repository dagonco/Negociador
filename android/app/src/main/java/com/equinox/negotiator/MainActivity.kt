package com.equinox.negotiator

import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.compose.runtime.getValue
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.equinox.negotiator.data.NegotiatorApi
import com.equinox.negotiator.ui.theme.NegotiatorTheme
import com.equinox.negotiator.ui.HomeActions
import com.equinox.negotiator.ui.HomeScreen
import com.equinox.negotiator.ui.HomeViewModel

class MainActivity : ComponentActivity() {
    private val viewModel: HomeViewModel by viewModels { HomeViewModel.factory(NegotiatorApi()) }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        setContent {
            NegotiatorTheme {
                val state by viewModel.state.collectAsStateWithLifecycle()
                val howItWorks by viewModel.howItWorks.collectAsStateWithLifecycle()
                HomeScreen(
                    state = state,
                    howItWorks = howItWorks,
                    actions = HomeActions(
                        onOpenRequest = viewModel::openRequest,
                        onEditWishes = viewModel::editWishes,
                        onSetTogether = viewModel::setTogether,
                        onNegotiate = viewModel::negotiate,
                        onSendText = viewModel::sendText,
                        onBack = viewModel::back,
                        onChangeRequest = viewModel::changeRequest,
                        onAuthorize = viewModel::authorize,
                        onRetry = viewModel::retry,
                        onReset = viewModel::reset,
                        onToggleHowItWorks = viewModel::toggleHowItWorks,
                    ),
                )
            }
        }
    }
}
