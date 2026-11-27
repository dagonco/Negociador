package com.equinox.negotiator.data

import com.equinox.negotiator.domain.AgentEvent
import com.equinox.negotiator.domain.DashboardView
import com.equinox.negotiator.domain.GoalRequest
import com.equinox.negotiator.domain.NegotiatorException
import com.equinox.negotiator.domain.ServiceKind
import com.equinox.negotiator.ui.preview.SampleData
import kotlinx.coroutines.flow.toList
import kotlinx.coroutines.runBlocking
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Before
import org.junit.Test

class NegotiatorApiTest {
    private val server = MockWebServer()
    private lateinit var api: NegotiatorApi

    @Before
    fun setUp() {
        server.start()
        api = NegotiatorApi(baseUrl = server.url("/").toString().trimEnd('/'))
    }

    @After
    fun tearDown() = server.close()

    @Test
    fun `reads the services`() = runBlocking {
        server.enqueue(MockResponse.Builder().body(Fixtures.SERVICES_RESPONSE).build())

        val services = api.services()

        assertEquals(listOf("Mockerdrola", "Mockerdrola", "Mockvistar"), services.services.map { it.company })
        assertEquals(false, services.energy!!.togetherByDefault)
        assertEquals("/api/services", server.takeRequest().url.encodedPath)
    }

    @Test
    fun `starts a goal from the form and returns the goal id`() = runBlocking {
        server.enqueue(MockResponse.Builder().code(201).body("""{"goal_id": "g-1"}""").build())

        val goalId = api.startGoal(GoalRequest.Form(SampleData.scenarioAWishes))

        val request = server.takeRequest()
        assertEquals("g-1", goalId)
        assertEquals("/api/goals", request.url.encodedPath)
        assertEquals(
            """{"service":"telecom","wishes":{"fiber_mbps":1000,"mobile_lines":3,"mobile_data":"unlimited","tv":"series","max_permanence_months":24,"max_monthly_eur":null}}""",
            request.body?.utf8(),
        )
    }

    @Test
    fun `starts an energy goal from the energy wishes`() = runBlocking {
        server.enqueue(MockResponse.Builder().code(201).body("""{"goal_id": "g-3"}""").build())

        api.startGoal(GoalRequest.Form(SampleData.energyWishes))

        assertEquals(
            """{"service":"energy","wishes":{"renewable_only":false,"accept_indexed":false,"max_permanence_months":24,"adjust_power":true,"consumption_months":12}}""",
            server.takeRequest().body?.utf8(),
        )
    }

    @Test
    fun `starts a goal from free text`() = runBlocking {
        server.enqueue(MockResponse.Builder().code(201).body("""{"goal_id": "g-2"}""").build())

        api.startGoal(GoalRequest.Text("quita una línea"))

        assertEquals("""{"text":"quita una línea"}""", server.takeRequest().body?.utf8())
    }

    @Test
    fun `a goal while another one runs is reported`() = runBlocking {
        server.enqueue(MockResponse.Builder().code(409).build())

        try {
            api.startGoal(GoalRequest.Text("mejora mi luz"))
            fail("expected GoalAlreadyRunning")
        } catch (e: NegotiatorException.GoalAlreadyRunning) {
            // expected
        }
    }

    @Test
    fun `streams events until the proposal`() = runBlocking {
        val body = "data: ${Fixtures.WISHES_EVENT}\n\ndata: ${Fixtures.STEP_EVENT}\n\ndata: ${Fixtures.PROPOSAL_EVENT.replace("\n", " ")}\n\n"
        server.enqueue(
            MockResponse.Builder().addHeader("Content-Type", "text/event-stream").body(body).build(),
        )

        val events = api.events("g-1").toList()

        assertEquals(3, events.size)
        assertTrue(events[0] is AgentEvent.WishesUnderstood)
        assertTrue(events[1] is AgentEvent.Step)
        assertTrue(events[2] is AgentEvent.ProposalReady)
    }

    @Test
    fun `an unclear event ends the stream`() = runBlocking {
        val body = "data: ${Fixtures.STEP_EVENT}\n\ndata: ${Fixtures.UNCLEAR_EVENT}\n\ndata: ${Fixtures.STEP_EVENT}\n\n"
        server.enqueue(
            MockResponse.Builder().addHeader("Content-Type", "text/event-stream").body(body).build(),
        )

        val events = api.events("g-1").toList()

        assertEquals(2, events.size)
        assertTrue(events[1] is AgentEvent.Unclear)
    }

    @Test
    fun `authorize returns the updated services and the energy block, and maps an expired proposal`() = runBlocking {
        server.enqueue(
            MockResponse.Builder()
                .body("""{"status": "executed", "services": [${Fixtures.PACK_GAS_SERVICE}], "energy": ${Fixtures.ENERGY}}""")
                .build(),
        )
        server.enqueue(MockResponse.Builder().code(410).build())

        val portfolio = api.authorize("p-1")
        assertEquals("Pack Dúo: luz y gas con Falsesa", portfolio.services.single().packNote)
        assertEquals("Luz y gas · precio fijo · potencia ajustable", portfolio.energy?.summary)
        try {
            api.authorize("p-1")
            fail("expected ProposalGone")
        } catch (e: NegotiatorException.ProposalGone) {
            // expected
        }
    }

    @Test
    fun `discard posts to the proposal's discard endpoint and fails on an error code`() = runBlocking {
        server.enqueue(MockResponse.Builder().code(204).build())
        server.enqueue(MockResponse.Builder().code(409).build())

        api.discard("p-1")
        val request = server.takeRequest()
        assertEquals("POST", request.method)
        assertEquals("/api/proposals/p-1/discard", request.url.encodedPath)
        try {
            api.discard("p-1")
            fail("expected UnexpectedResponse")
        } catch (e: NegotiatorException.UnexpectedResponse) {
            assertEquals(409, e.status)
        }
    }

    @Test
    fun `reset posts to the reset endpoint`() = runBlocking {
        server.enqueue(MockResponse.Builder().code(204).build())

        api.reset()

        assertEquals("/api/reset", server.takeRequest().url.encodedPath)
    }

    @Test
    fun `showScreen posts the view to the screen endpoint and fails on an error code`() = runBlocking {
        server.enqueue(MockResponse.Builder().code(204).build())
        server.enqueue(MockResponse.Builder().code(204).build())
        server.enqueue(MockResponse.Builder().code(500).build())

        api.showScreen(DashboardView.HowItWorks)
        val how = server.takeRequest()
        assertEquals("POST", how.method)
        assertEquals("/api/screen", how.url.encodedPath)
        assertEquals("""{"view":"how"}""", how.body?.utf8())
        api.showScreen(DashboardView.Market)
        assertEquals("""{"view":"market"}""", server.takeRequest().body?.utf8())
        try {
            api.showScreen(DashboardView.Market)
            fail("expected UnexpectedResponse")
        } catch (e: NegotiatorException.UnexpectedResponse) {
            assertEquals(500, e.status)
        }
    }
}
