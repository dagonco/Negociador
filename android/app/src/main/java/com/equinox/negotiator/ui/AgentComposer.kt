package com.equinox.negotiator.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.defaultMinSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.unit.dp

/** What the field suggests once it has focus. */
internal const val AGENT_EXAMPLE = "Ej.: bájame la luz"

/**
 * The chat composer pinned at the bottom of home: a large rounded field "Díselo a tu agente…" and the "Enviar" button,
 * disabled while the field is empty. The agent chooses the service, so the sentence carries no service. [draft] is the
 * text the field starts with (the sentence the agent did not understand); a new [draft] replaces what is typed.
 */
@Composable
fun AgentComposer(draft: String, onSend: (String) -> Unit) {
    var text by rememberSaveable(draft) { mutableStateOf(draft) }
    var focused by remember { mutableStateOf(false) }
    val hasText = text.isNotBlank()
    BottomBar(shape = RoundedCornerShape(topStart = 24.dp, topEnd = 24.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.Bottom) {
            OutlinedTextField(
                value = text,
                onValueChange = { text = it },
                modifier = Modifier.weight(1f).defaultMinSize(minHeight = 52.dp).onFocusChanged { focused = it.isFocused },
                placeholder = { Text(if (focused) AGENT_EXAMPLE else "Díselo a tu agente…", style = MaterialTheme.typography.bodyLarge) },
                leadingIcon = { Icon(Icons.Filled.AutoAwesome, contentDescription = null, tint = MaterialTheme.colorScheme.primary) },
                textStyle = MaterialTheme.typography.bodyLarge,
                shape = RoundedCornerShape(26.dp),
                minLines = 1,
                maxLines = 4,
                colors = TextFieldDefaults.colors(
                    focusedContainerColor = MaterialTheme.colorScheme.surface,
                    unfocusedContainerColor = MaterialTheme.colorScheme.surface,
                    focusedIndicatorColor = MaterialTheme.colorScheme.primary,
                    unfocusedIndicatorColor = MaterialTheme.colorScheme.outlineVariant,
                ),
            )
            Button(
                onClick = { onSend(text.trim()) },
                enabled = hasText,
                modifier = Modifier.height(56.dp),
                contentPadding = PaddingValues(start = 16.dp, end = 20.dp),
            ) {
                Icon(Icons.AutoMirrored.Filled.Send, contentDescription = null, Modifier.size(20.dp))
                Spacer(Modifier.width(8.dp))
                Text("Enviar", style = MaterialTheme.typography.labelLarge)
            }
        }
    }
}
