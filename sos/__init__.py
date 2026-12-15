"""sos/ - real emergency alerts to the guardian.

When the user says "help me" / "emergency" / "SOS" (or the dashboard's SOS
button is pressed), SENSE records the alert, saves one snapshot, and starts a
short-lived SEPARATE PROCESS (python -m sos.dispatch) that sends the alert by
Telegram (and/or SMS through Twilio). The camera loop never waits for the
network, and no thread is added (the same pattern as the `say` process).

This is the only part of SENSE that uses the internet, and only for an
alert the user or guardian triggered, only to the configured guardian.
Object detection, face recognition and everything else stay offline.

    config     where the bot token / chat id come from (env or private file)
    store      the sos_alerts table, de-duplication, legacy settings keys
    message    the alert text
    providers  Telegram Bot API, Twilio SMS (both plain HTTPS, no new packages)
    dispatch   the sending process (retries, delivery status)
    trigger    create an alert + snapshot and start the sending process
"""
