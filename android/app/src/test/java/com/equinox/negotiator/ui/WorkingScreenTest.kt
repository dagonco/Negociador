package com.equinox.negotiator.ui

import com.equinox.negotiator.domain.Ask
import com.equinox.negotiator.domain.HomeState
import com.equinox.negotiator.ui.preview.SampleData
import org.junit.Assert.assertEquals
import org.junit.Test

class WorkingScreenTest {
    private val textAsk = Ask.Text(SampleData.portfolio, "quita una línea")

    @Test
    fun `text mode shows the sentence until the agent has said what it understood`() {
        val state = HomeState.Working(textAsk)

        assertEquals("«quita una línea»", requestLine(state))
    }

    @Test
    fun `the summary replaces the sentence`() {
        val state = HomeState.Working(textAsk, "1 Gb · 1 línea ilimitada")

        assertEquals("Negociando: 1 Gb · 1 línea ilimitada", requestLine(state))
    }

    @Test
    fun `form mode shows the summary of the first event`() {
        val state = HomeState.Working(SampleData.telecomAsk, "1 Gb · 3 líneas ilimitadas · Series y cine")

        assertEquals("Negociando: 1 Gb · 3 líneas ilimitadas · Series y cine", requestLine(state))
    }
}
