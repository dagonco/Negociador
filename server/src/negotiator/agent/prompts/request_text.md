The holder wrote what they want in their own words:

"{text}"

First decide which ONE service the sentence is about (see "Which service"). Then translate the sentence into `wishes` for that service: start from the current `wishes` that the entry of that service in `get_current_services` returns, change only what the sentence asks for, and keep the other fields as they are. A relative change ("una línea menos", "otra línea más") is relative to the current value. Limits the holder states are mandatory: "sin permanencia" is `max_permanence_months` 0, and for telecom "como mucho 80 euros al mes" is `max_monthly_eur` 80. Send the full `wishes` object to `request_offers`; the service shows the holder what you understood.
