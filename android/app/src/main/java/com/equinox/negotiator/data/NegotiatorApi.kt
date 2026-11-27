package com.equinox.negotiator.data

import com.equinox.negotiator.domain.AgentEvent
import com.equinox.negotiator.domain.DashboardView
import com.equinox.negotiator.domain.GoalRequest
import com.equinox.negotiator.domain.NegotiatorException
import com.equinox.negotiator.domain.NegotiatorGateway
import com.equinox.negotiator.domain.Portfolio
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.sse.EventSource
import okhttp3.sse.EventSourceListener
import okhttp3.sse.EventSources
import java.io.IOException
import java.util.concurrent.TimeUnit

/** The phone reaches the laptop through `adb reverse tcp:8080 tcp:8080`. */
const val NEGOTIATOR_BASE_URL = "http://localhost:8080"

/** [NegotiatorGateway] over the server's HTTP + SSE API. */
class NegotiatorApi(
    private val baseUrl: String = NEGOTIATOR_BASE_URL,
    private val client: OkHttpClient = OkHttpClient(),
) : NegotiatorGateway {

    // A negotiation can stay silent for a while: the stream has no read timeout.
    private val streamClient = client.newBuilder().readTimeout(0, TimeUnit.MILLISECONDS).build()

    override suspend fun services(): Portfolio =
        send(Request.Builder().url("$baseUrl/api/services").build()) { response ->
            response.requireSuccess()
            NegotiatorJson.decodeFromString<ServicesResponseDto>(response.body.string()).toDomain()
        }

    override suspend fun startGoal(request: GoalRequest): String {
        val body = NegotiatorJson.encodeToString(request.toRequestJson())
        val httpRequest = Request.Builder().url("$baseUrl/api/goals").post(body.toJsonBody()).build()
        return send(httpRequest) { response ->
            if (response.code == 409) throw NegotiatorException.GoalAlreadyRunning()
            response.requireSuccess()
            NegotiatorJson.decodeFromString<GoalResponseDto>(response.body.string()).goalId
        }
    }

    override fun events(goalId: String): Flow<AgentEvent> = callbackFlow {
        val request = Request.Builder()
            .url("$baseUrl/api/goals/$goalId/events")
            .header("Accept", "text/event-stream")
            .build()
        val listener = object : EventSourceListener() {
            override fun onEvent(eventSource: EventSource, id: String?, type: String?, data: String) {
                val event = try {
                    parseAgentEvent(data)
                } catch (e: Exception) {
                    close(e)
                    return
                }
                if (event != null) trySend(event)
                if (event is AgentEvent.ProposalReady || event is AgentEvent.Failure || event is AgentEvent.Unclear) close()
            }

            override fun onClosed(eventSource: EventSource) {
                close()
            }

            override fun onFailure(eventSource: EventSource, t: Throwable?, response: Response?) {
                close(if (response != null) NegotiatorException.UnexpectedResponse(response.code) else NegotiatorException.Unreachable(t))
            }
        }
        val source = EventSources.createFactory(streamClient).newEventSource(request, listener)
        awaitClose { source.cancel() }
    }

    override suspend fun authorize(proposalId: String): Portfolio {
        val request = Request.Builder().url("$baseUrl/api/proposals/$proposalId/authorize").post("".toRequestBody()).build()
        return send(request) { response ->
            if (response.code == 404 || response.code == 410) throw NegotiatorException.ProposalGone()
            response.requireSuccess()
            NegotiatorJson.decodeFromString<AuthorizeResponseDto>(response.body.string()).toDomain()
        }
    }

    override suspend fun discard(proposalId: String) {
        val request = Request.Builder().url("$baseUrl/api/proposals/$proposalId/discard").post("".toRequestBody()).build()
        send(request) { it.requireSuccess() }
    }

    override suspend fun reset() {
        val request = Request.Builder().url("$baseUrl/api/reset").post("".toRequestBody()).build()
        send(request) { it.requireSuccess() }
    }

    override suspend fun showScreen(view: DashboardView) {
        val name = when (view) {
            DashboardView.Market -> "market"
            DashboardView.HowItWorks -> "how"
        }
        val body = """{"view":"$name"}""".toJsonBody()
        send(Request.Builder().url("$baseUrl/api/screen").post(body).build()) { it.requireSuccess() }
    }

    private suspend fun <T> send(request: Request, handle: (Response) -> T): T = withContext(Dispatchers.IO) {
        try {
            client.newCall(request).execute().use(handle)
        } catch (e: IOException) {
            throw NegotiatorException.Unreachable(e)
        }
    }

    private fun Response.requireSuccess() {
        if (!isSuccessful) throw NegotiatorException.UnexpectedResponse(code)
    }

    private fun String.toJsonBody() = toRequestBody("application/json; charset=utf-8".toMediaType())
}
