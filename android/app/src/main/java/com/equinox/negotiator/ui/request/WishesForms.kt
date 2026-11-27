package com.equinox.negotiator.ui.request

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.equinox.negotiator.domain.ElectricityWishes
import com.equinox.negotiator.domain.GasWishes
import com.equinox.negotiator.domain.TelecomWishes
import com.equinox.negotiator.domain.Wishes

/**
 * The controls of the wishes of any service, compact: filter chips for the yes or no, segmented buttons for a single
 * choice, a stepper for the lines. When [together] is true the "Luz y gas juntos" chip (the energy switch) is shown,
 * on when [togetherOn].
 */
@Composable
fun WishesForm(
    wishes: Wishes,
    onChange: (Wishes) -> Unit,
    modifier: Modifier = Modifier,
    together: Boolean = false,
    togetherOn: Boolean = false,
    onSetTogether: (Boolean) -> Unit = {},
) {
    when (wishes) {
        is TelecomWishes -> TelecomForm(wishes, onChange, modifier)
        is ElectricityWishes -> ElectricityForm(wishes, onChange, modifier, together, togetherOn, onSetTogether)
        is GasWishes -> GasForm(wishes, onChange, modifier, together, togetherOn, onSetTogether)
    }
}

@Composable
private fun TelecomForm(wishes: TelecomWishes, onChange: (Wishes) -> Unit, modifier: Modifier) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Setting("Fibra") {
            OptionSelector(FiberOptions, wishes.fiberMbps, { onChange(wishes.copy(fiberMbps = it)) })
        }
        StepperRow(
            label = "Líneas móviles",
            value = wishes.mobileLines,
            canDecrease = wishes.canChangeLines(-1),
            canIncrease = wishes.canChangeLines(+1),
            onDecrease = { onChange(wishes.withMobileLines(wishes.mobileLines - 1)) },
            onIncrease = { onChange(wishes.withMobileLines(wishes.mobileLines + 1)) },
        )
        Setting("Datos") {
            OptionSelector(MobileDataOptions, wishes.mobileData, { onChange(wishes.copy(mobileData = it)) })
        }
        Setting("TV") {
            OptionSelector(TvOptions, wishes.tv, { onChange(wishes.copy(tv = it)) })
        }
        Setting("Permanencia") {
            OptionSelector(PermanenceOptions, wishes.maxPermanenceMonths, { onChange(wishes.withMaxPermanence(it)) })
        }
        Setting("Presupuesto al mes") {
            OptionSelector(budgetOptions(wishes.maxMonthlyEur), wishes.maxMonthlyEur, { onChange(wishes.copy(maxMonthlyEur = it)) })
        }
    }
}

@Composable
private fun ElectricityForm(
    wishes: ElectricityWishes,
    onChange: (Wishes) -> Unit,
    modifier: Modifier,
    together: Boolean,
    togetherOn: Boolean,
    onSetTogether: (Boolean) -> Unit,
) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Setting("Tus condiciones") {
            ChipGroup {
                if (together) ChipOption("Luz y gas juntos", togetherOn, onSetTogether)
                ChipOption("Solo renovable", wishes.renewableOnly) { onChange(wishes.copy(renewableOnly = it)) }
                ChipOption(
                    if (wishes.withGas) "Acepto indexado o regulado" else "Acepto precio indexado",
                    wishes.acceptIndexed,
                ) { onChange(wishes.copy(acceptIndexed = it)) }
                ChipOption("Ajusta mi potencia", wishes.adjustPower) { onChange(wishes.copy(adjustPower = it)) }
            }
        }
        PermanenceSetting(wishes, onChange)
        Setting("Consumo a evaluar") {
            OptionSelector(consumptionOptions(wishes.consumptionMonths), wishes.consumptionMonths, { onChange(wishes.withConsumptionMonths(it)) })
        }
    }
}

@Composable
private fun GasForm(
    wishes: GasWishes,
    onChange: (Wishes) -> Unit,
    modifier: Modifier,
    together: Boolean,
    togetherOn: Boolean,
    onSetTogether: (Boolean) -> Unit,
) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(14.dp)) {
        Setting("Tus condiciones") {
            ChipGroup {
                if (together) ChipOption("Luz y gas juntos", togetherOn, onSetTogether)
                ChipOption("Acepto la TUR", wishes.acceptIndexed) { onChange(wishes.copy(acceptIndexed = it)) }
            }
            Text(
                "La TUR se revisa cada trimestre.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
            )
        }
        PermanenceSetting(wishes, onChange)
    }
}

@Composable
private fun PermanenceSetting(wishes: Wishes, onChange: (Wishes) -> Unit) {
    Setting("Permanencia") {
        OptionSelector(PermanenceOptions, wishes.maxPermanenceMonths, { onChange(wishes.withMaxPermanence(it)) })
    }
}
