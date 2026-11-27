package com.equinox.negotiator.ui

import com.equinox.negotiator.domain.NegotiatorException

fun Throwable.toUserMessage(): String = when (this) {
    is NegotiatorException.Unreachable ->
        "No consigo hablar con tu agente. Comprueba la conexión con el servidor."
    is NegotiatorException.GoalAlreadyRunning ->
        "Ya hay una negociación en marcha. Mantén pulsado el título para empezar de cero."
    is NegotiatorException.ProposalGone ->
        "La propuesta ya no está vigente. Vuelve a empezar."
    else ->
        "Algo ha fallado. Vuelve a intentarlo."
}
