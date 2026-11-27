package com.equinox.negotiator.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

private val RailWidth = 28.dp

/**
 * A vertical timeline of the steps in arrival order, the newest at the bottom: done steps are checked and joined by a
 * line, the latest one shows a progress indicator.
 */
@Composable
fun StepsList(steps: List<String>, modifier: Modifier = Modifier) {
    val listState = rememberLazyListState()
    LaunchedEffect(steps.size) {
        if (steps.isNotEmpty()) listState.animateScrollToItem(steps.lastIndex)
    }
    LazyColumn(modifier, listState) {
        itemsIndexed(steps) { index, step -> Step(step, isLatest = index == steps.lastIndex) }
    }
}

@Composable
private fun Step(text: String, isLatest: Boolean) {
    val primary = MaterialTheme.colorScheme.primary
    Row(Modifier.fillMaxWidth().height(IntrinsicSize.Min), horizontalArrangement = Arrangement.spacedBy(14.dp)) {
        Column(Modifier.width(RailWidth), horizontalAlignment = Alignment.CenterHorizontally) {
            if (isLatest) {
                CircularProgressIndicator(Modifier.size(RailWidth), color = primary, strokeWidth = 3.dp)
            } else {
                Box(Modifier.size(RailWidth).clip(CircleShape).background(primary), contentAlignment = Alignment.Center) {
                    Icon(Icons.Filled.Check, contentDescription = null, Modifier.size(18.dp), tint = MaterialTheme.colorScheme.onPrimary)
                }
                Box(
                    Modifier
                        .padding(top = 4.dp)
                        .width(2.dp)
                        .weight(1f)
                        .alpha(0.35f)
                        .clip(RoundedCornerShape(1.dp))
                        .background(primary),
                )
            }
        }
        Column(Modifier.padding(bottom = if (isLatest) 0.dp else 22.dp)) {
            Text(
                text,
                Modifier.padding(top = 2.dp),
                style = MaterialTheme.typography.bodyLarge,
                fontWeight = if (isLatest) FontWeight.Medium else FontWeight.Normal,
                color = if (isLatest) MaterialTheme.colorScheme.onSurface else MaterialTheme.colorScheme.onSurfaceVariant,
            )
            if (isLatest) {
                Text(
                    "Esto puede tardar unos segundos",
                    Modifier.padding(top = 2.dp),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}
