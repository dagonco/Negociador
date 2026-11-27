@file:OptIn(ExperimentalLayoutApi::class)

package com.equinox.negotiator.ui.request

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** A captioned control of the form. */
@Composable
fun Setting(label: String, modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(label, style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
        content()
    }
}

/** One tap picks one of a few values; all options are visible at once, as segmented buttons. */
@Composable
fun <T> OptionSelector(
    options: List<Pair<T, String>>,
    selected: T,
    onSelect: (T) -> Unit,
    modifier: Modifier = Modifier,
) {
    SingleChoiceSegmentedButtonRow(modifier.fillMaxWidth()) {
        options.forEachIndexed { index, (value, label) ->
            val isSelected = value == selected
            SegmentedButton(
                selected = isSelected,
                onClick = { onSelect(value) },
                shape = SegmentedButtonDefaults.itemShape(index, options.size),
                icon = { if (isSelected && options.size <= 4) Icon(Icons.Filled.Check, contentDescription = null, Modifier.size(16.dp)) },
                contentPadding = PaddingValues(horizontal = 4.dp),
                label = {
                    Text(label, style = MaterialTheme.typography.labelMedium.copy(fontSize = 13.sp), maxLines = 1, overflow = TextOverflow.Ellipsis)
                },
            )
        }
    }
}

/** A yes or no as a filter chip with a check when it is on; chips of a group wrap onto the next line. */
@Composable
fun ChipOption(label: String, checked: Boolean, onCheckedChange: (Boolean) -> Unit) {
    FilterChip(
        selected = checked,
        onClick = { onCheckedChange(!checked) },
        label = { Text(label, style = MaterialTheme.typography.labelLarge) },
        leadingIcon = if (checked) {
            { Icon(Icons.Filled.Check, contentDescription = null, Modifier.size(18.dp)) }
        } else {
            null
        },
    )
}

@Composable
fun ChipGroup(content: @Composable () -> Unit) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(0.dp)) { content() }
}

/** A number with a minus and a plus at its right. */
@Composable
fun StepperRow(
    label: String,
    value: Int,
    canDecrease: Boolean,
    canIncrease: Boolean,
    onDecrease: () -> Unit,
    onIncrease: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Row(modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(label, Modifier.weight(1f), style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.onSurfaceVariant)
        FilledTonalIconButton(onClick = onDecrease, enabled = canDecrease) { Icon(Icons.Filled.Remove, contentDescription = "Una línea menos") }
        Text(
            value.toString(),
            Modifier.width(36.dp),
            style = MaterialTheme.typography.titleLarge,
            color = MaterialTheme.colorScheme.onSurface,
            textAlign = TextAlign.Center,
        )
        FilledTonalIconButton(onClick = onIncrease, enabled = canIncrease) { Icon(Icons.Filled.Add, contentDescription = "Una línea más") }
    }
}
