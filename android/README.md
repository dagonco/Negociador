# El negociador (Android)

Phone app of the demo: sends the holder's wishes (form of one service, or a free sentence whose service the agent chooses) to the agent service and renders what the service sends (over the server's HTTP + SSE API: telecom, electricity, gas, and electricity plus gas). One screen with states: Home (services and the composer), Requesting ("Qué buscas": the form of one service), Working, Proposal, Error. On the proposal, "Autorizar" contracts it and goes back to Home with the new contracts and the line "Cambio hecho. Así quedan tus servicios."; "Cambiar lo que pido" (or the back gesture) goes back to the form with what was asked (after a sentence, the form of the service the agent chose, from the `wishes` event), contracting nothing. Any card opens the form from the current contract, so tariffs can be iterated indefinitely. UI: Material 3 (`androidx.compose.material3`), "Azul Telefónica" palette in `ui/theme/NegotiatorTheme.kt`, no Mística. Every screen has a top app bar: back arrow (request and proposal only), title and a "?" button. A long press on the title of the top bar (on any screen: "El negociador" on Home) resets the demo. Home has a composer pinned at the bottom ("Díselo a tu agente…" and "Enviar", disabled while empty): it sends `POST /api/goals {"text"}` with no service and goes to the negotiating screen, which shows the sentence until the `wishes` event brings the service and the summary. If the agent answers `unclear` the app goes back to Home with the message in a card and the sentence in the composer. The request screen is the form only, with a fixed "Negociar" button. The "?" button: it switches the projected dashboard to "Cómo funciona" (`POST /api/screen` with `{"view":"how"}`) and back to the market (`{"view":"market"}`); a negotiation or a reset turns it off without a call, because the dashboard returns by itself. Its failures are ignored.

## Build

JDK 21 and the Android SDK (`sdk.dir` in `local.properties`) are required.

    export JAVA_HOME=<path to a JDK 21>
    cd android
    ./gradlew assembleDebug testDebugUnitTest

## Install and run

The app talks to `http://localhost:8080` (one constant, `NEGOTIATOR_BASE_URL` in `data/NegotiatorApi.kt`). Start the agent service on the laptop, then:

    adb reverse tcp:8080 tcp:8080
    ./gradlew installDebug
    adb shell am start -n com.equinox.negotiator/.MainActivity

## Review the UI without the server

`@Preview`s for every state are in `ui/preview/HomePreviews.kt`; sample data mirrors what the real server sends (telecom scenario A; luz y gas split and pack). The debug build also has `StatePreviewActivity` (debug source set only, not in release; the request screens are live):

    adb -e shell am start -S -n com.equinox.negotiator/.StatePreviewActivity [--ez how true] --es state home|home_text|home_unclear|telecom|electricity|gas|energy|working|working_text|proposal|electricity_proposal|energy_proposal|pack_proposal|changed|error
