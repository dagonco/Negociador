package com.equinox.negotiator.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Bolt
import androidx.compose.material.icons.outlined.LocalFireDepartment
import androidx.compose.material.icons.outlined.Router
import androidx.compose.material.icons.outlined.Schedule
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.equinox.negotiator.domain.Service
import com.equinox.negotiator.domain.ServiceKind

/** One compact card per service; with [onSelect] the whole card is tappable and opens the request of that service. */
@Composable
fun ServicesList(services: List<Service>, modifier: Modifier = Modifier, onSelect: ((Service) -> Unit)? = null) {
    Column(modifier, verticalArrangement = Arrangement.spacedBy(12.dp)) {
        services.forEach { service -> ServiceCard(service, onSelect?.let { { it(service) } }) }
    }
}

@Composable
private fun ServiceCard(service: Service, onClick: (() -> Unit)?) {
    val colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerLow)
    val content: @Composable () -> Unit = { ServiceCardContent(service) }
    if (onClick != null) {
        Card(onClick, Modifier.fillMaxWidth(), shape = CardShape, colors = colors) { content() }
    } else {
        Card(Modifier.fillMaxWidth(), shape = CardShape, colors = colors) { content() }
    }
}

/** Kind, company and plan with the monthly price at the right; below, up to three highlights and the notes. */
@Composable
private fun ServiceCardContent(service: Service) {
    val price = service.priceText()
    Column(Modifier.padding(horizontal = 16.dp, vertical = 14.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.Top) {
            Avatar(service.kind.icon())
            Column(Modifier.weight(1f)) {
                Caption(service.kind.label())
                Text(service.company, style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.onSurface)
                Text(service.plan, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            MonthlyPrice(price.first)
        }
        Column(Modifier.padding(start = 52.dp, top = 8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            val highlights = service.highlights.take(3).joinToString(" · ") { it.value }
            if (highlights.isNotEmpty()) {
                Text(highlights, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            price.then?.let {
                Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            service.permanenceNote?.let { WarnPill(it, Icons.Outlined.Schedule) }
            service.packNote?.let {
                Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

/** "68,00 €/mes", with a small "unos" above when the amount is an estimate. */
@Composable
private fun MonthlyPrice(text: String) {
    val estimated = text.startsWith("unos ")
    Column(horizontalAlignment = Alignment.End) {
        if (estimated) Text("unos", style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        Text(
            text.removePrefix("unos "),
            style = MaterialTheme.typography.titleMedium,
            fontWeight = FontWeight.SemiBold,
            color = MaterialTheme.colorScheme.onSurface,
            textAlign = TextAlign.End,
            maxLines = 1,
        )
    }
}

fun ServiceKind.icon(): ImageVector = when (this) {
    ServiceKind.Electricity, ServiceKind.Energy -> Icons.Outlined.Bolt
    ServiceKind.Gas -> Icons.Outlined.LocalFireDepartment
    ServiceKind.Telecom -> Icons.Outlined.Router
}

/** "Luz", "Gas"; the telecom card is named by what it holds. */
fun ServiceKind.label() = when (this) {
    ServiceKind.Electricity -> "Luz"
    ServiceKind.Gas -> "Gas"
    ServiceKind.Telecom -> "Móvil, fibra y TV"
    ServiceKind.Energy -> "Luz y gas"
}
