@file:OptIn(ExperimentalLayoutApi::class)

package com.equinox.negotiator.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.TrendingDown
import androidx.compose.material.icons.automirrored.filled.TrendingUp
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Verified
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.equinox.negotiator.domain.Change
import com.equinox.negotiator.domain.Offer
import com.equinox.negotiator.domain.Proposal
import com.equinox.negotiator.domain.ProposalKind
import com.equinox.negotiator.domain.Seal
import com.equinox.negotiator.ui.theme.extraColors

/**
 * What the holder pays month by month, who offers it and why, and the seals as small chips; compact enough to fit one
 * screen. The authorize actions live outside, in the fixed bottom bar.
 */
@Composable
fun ProposalCard(proposal: Proposal, modifier: Modifier = Modifier) {
    if (proposal.kind == ProposalKind.Keep) return KeepCard(proposal, modifier)
    Column(modifier, verticalArrangement = Arrangement.spacedBy(12.dp)) {
        ProposalSurface {
            PriceHeadline(proposal)
            if (proposal.changes.size > 1) {
                Text(
                    proposal.title,
                    Modifier.padding(top = 16.dp),
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                Column(Modifier.padding(top = 8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    proposal.changes.forEach { ChangeBlock(it) }
                }
            } else {
                HorizontalDivider(Modifier.padding(vertical = 12.dp), color = MaterialTheme.colorScheme.outlineVariant)
                proposal.changes.forEach { OfferSummary(it.after) }
            }
            Comparison(proposal, Modifier.padding(top = 12.dp))
            Column(Modifier.padding(top = 16.dp)) {
                Caption("Por qué", color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(proposal.why, Modifier.padding(top = 2.dp), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurface)
            }
        }
        Seals(proposal.seals)
    }
}

@Composable
private fun ProposalSurface(content: @Composable () -> Unit) {
    Card(
        Modifier.fillMaxWidth(),
        shape = CardShape,
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerLow),
    ) { Column(Modifier.padding(16.dp)) { content() } }
}

/** What the holder has is the best: the title, what they keep paying, why and how the negotiation went. No offer, no seals. */
@Composable
private fun KeepCard(proposal: Proposal, modifier: Modifier = Modifier) {
    Column(modifier) {
        ProposalSurface {
            Avatar(Icons.Filled.CheckCircle, container = MaterialTheme.extraColors.okContainer, tint = MaterialTheme.extraColors.ok)
            Text(
                proposal.title,
                Modifier.padding(top = 12.dp),
                style = MaterialTheme.typography.headlineSmall,
                color = MaterialTheme.colorScheme.onSurface,
            )
            Text(
                "Sigues pagando ${formatMonthly(proposal.beforeMonthlyEur, proposal.monthlyIsEstimate)}",
                Modifier.padding(top = 12.dp),
                style = MaterialTheme.typography.titleMedium,
                color = MaterialTheme.colorScheme.onSurface,
            )
            proposal.contrast?.let {
                Text(it, Modifier.padding(top = 8.dp), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurface)
            }
            Column(Modifier.padding(top = 16.dp)) {
                Caption("Por qué", color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(proposal.why, Modifier.padding(top = 2.dp), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurface)
            }
            if (proposal.negotiationNote.isNotBlank()) {
                Text(
                    proposal.negotiationNote,
                    Modifier.padding(top = 12.dp),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

/**
 * The month-by-month price first: the figure of the first period, how long it lasts, and what the holder pays today.
 * With several changes, the combined monthly prices of the proposal.
 */
@Composable
private fun PriceHeadline(proposal: Proposal) {
    val change = proposal.changes.singleOrNull()
    val price = change?.after?.priceText() ?: PriceText(formatMonthly(proposal.afterMonthlyEur, proposal.monthlyIsEstimate), null)
    val today = change?.before?.monthlyText() ?: formatMonthly(proposal.beforeMonthlyEur, proposal.monthlyIsEstimate)
    Column {
        if (change != null) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Avatar(change.service.icon(), size = 32.dp)
                Caption(change.service.label())
            }
        }
        Text(
            bigPrice(price.first),
            Modifier.padding(top = if (change != null) 12.dp else 0.dp),
            style = MaterialTheme.typography.displaySmall,
            color = MaterialTheme.colorScheme.onSurface,
        )
        price.then?.let {
            Text(it, style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.onSurface)
        }
        Text("Hoy pagas $today", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

/** "68,00 €/mes" with the unit smaller than the figure. */
@Composable
private fun bigPrice(text: String) = buildAnnotatedString {
    val unit = "€/mes"
    if (text.endsWith(unit)) {
        append(text.removeSuffix(unit))
        withStyle(SpanStyle(fontSize = 20.sp)) { append(unit) }
    } else {
        append(text)
    }
}

/** Company, plan and kind, the highlights on one line, then permanence and one-off costs. */
@Composable
private fun OfferSummary(offer: Offer, modifier: Modifier = Modifier) {
    Column(modifier) {
        Text(offer.company, style = MaterialTheme.typography.titleMedium, color = MaterialTheme.colorScheme.onSurface)
        SmallText("${offer.plan} · ${offer.kindLabel}", MaterialTheme.colorScheme.onSurfaceVariant)
        if (offer.highlights.isNotEmpty()) {
            Text(
                offer.highlights.joinToString(" · ") { it.value },
                Modifier.padding(top = 4.dp),
                style = MaterialTheme.typography.bodySmall.copy(fontWeight = FontWeight.Medium),
                color = MaterialTheme.colorScheme.onSurface,
            )
        }
        SmallText(
            listOfNotNull(permanenceText(offer.permanenceMonths), offer.oneOffNote).joinToString(" · "),
            MaterialTheme.colorScheme.onSurface,
        )
    }
}

/** One of two changes in its own block: supply and company, plan and kind, permanence, and the monthly price at the right. */
@Composable
private fun ChangeBlock(change: Change) {
    val offer = change.after
    val price = offer.priceText()
    Surface(Modifier.fillMaxWidth(), color = MaterialTheme.colorScheme.surface, shape = RoundedCornerShape(12.dp), border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)) {
        Row(Modifier.padding(horizontal = 12.dp, vertical = 10.dp), horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Avatar(change.service.icon(), size = 32.dp)
            Column(Modifier.weight(1f)) {
                Text(
                    "${change.service.label()} · ${offer.company}",
                    style = MaterialTheme.typography.titleSmall,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                SmallText("${offer.plan} · ${offer.kindLabel}", MaterialTheme.colorScheme.onSurfaceVariant)
                SmallText(permanenceText(offer.permanenceMonths), MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Column(horizontalAlignment = Alignment.End) {
                Text(
                    price.first,
                    style = MaterialTheme.typography.titleSmall,
                    fontWeight = FontWeight.SemiBold,
                    color = MaterialTheme.colorScheme.onSurface,
                    textAlign = TextAlign.End,
                )
                price.then?.let { SmallText(it, MaterialTheme.colorScheme.onSurfaceVariant) }
            }
        }
    }
}

/** The first-year difference as a pill, how the negotiation went and what the holder had; all secondary to the monthly price. */
@Composable
private fun Comparison(proposal: Proposal, modifier: Modifier = Modifier) {
    val difference = difference12mLabel(proposal.difference12mEur)
    Column(modifier, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        when (difference.tone) {
            DifferenceTone.Saving -> TonalPill(
                difference.text,
                Icons.AutoMirrored.Filled.TrendingDown,
                MaterialTheme.extraColors.okContainer,
                MaterialTheme.extraColors.onOkContainer,
                iconTint = MaterialTheme.extraColors.ok,
                big = true,
            )
            DifferenceTone.ExtraCost -> WarnPill(difference.text, Icons.AutoMirrored.Filled.TrendingUp, big = true)
            DifferenceTone.Neutral -> Text(difference.text, style = MaterialTheme.typography.titleSmall, color = MaterialTheme.colorScheme.onSurface)
        }
        // The point of the story of energy: readable, not a footnote.
        proposal.contrast?.let {
            Text(it, Modifier.padding(top = 2.dp), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurface)
        }
        if (proposal.negotiationNote.isNotBlank()) SmallText(proposal.negotiationNote, MaterialTheme.colorScheme.onSurfaceVariant)
        // With two changes "Hoy pagas" already says it, and the screen has no room for more.
        proposal.changes.singleOrNull()?.let {
            SmallText("Qué tenías: ${it.before.company}, ${it.before.plan}", MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun SmallText(text: String, color: Color) {
    Text(text, style = MaterialTheme.typography.bodySmall, color = color)
}

/** Small tonal chips: the title of each seal; the detail is read out by accessibility services. */
@Composable
private fun Seals(seals: List<Seal>) {
    FlowRow(Modifier.padding(horizontal = 4.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        seals.forEach { seal ->
            Box(Modifier.semantics { contentDescription = "${seal.title}. ${seal.detail}" }) {
                TonalPill(
                    seal.title,
                    Icons.Filled.Verified,
                    MaterialTheme.extraColors.okContainer,
                    MaterialTheme.extraColors.onOkContainer,
                    iconTint = MaterialTheme.extraColors.ok,
                )
            }
        }
    }
}
