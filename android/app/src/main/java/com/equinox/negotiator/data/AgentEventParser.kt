package com.equinox.negotiator.data

import com.equinox.negotiator.domain.AgentEvent
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.decodeFromJsonElement
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

// encodeDefaults: a null budget in the wishes must travel as `"max_monthly_eur": null`, not be left out.
internal val NegotiatorJson = Json {
    ignoreUnknownKeys = true
    encodeDefaults = true
}

/** Parses the `data:` payload of one SSE message; returns null for an event type this app does not know. */
fun parseAgentEvent(data: String): AgentEvent? {
    val event: JsonObject = NegotiatorJson.parseToJsonElement(data).jsonObject
    return when (event["type"]?.jsonPrimitive?.content) {
        "wishes" -> NegotiatorJson.decodeFromJsonElement<WishesEventDto>(event).let {
            AgentEvent.WishesUnderstood(it.wishes.toWishes(energy = it.service == "energy"), it.summary)
        }
        "unclear" -> AgentEvent.Unclear(NegotiatorJson.decodeFromJsonElement<UnclearEventDto>(event).message)
        "step" -> AgentEvent.Step(NegotiatorJson.decodeFromJsonElement<StepEventDto>(event).text)
        "proposal" -> AgentEvent.ProposalReady(NegotiatorJson.decodeFromJsonElement<ProposalEventDto>(event).proposal.toDomain())
        "error" -> AgentEvent.Failure(NegotiatorJson.decodeFromJsonElement<ErrorEventDto>(event).message)
        else -> null
    }
}
