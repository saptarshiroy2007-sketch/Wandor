# ADR-0012: Firebase Cloud Messaging for push, database stays on Supabase

**Status:** Deferred. **Not implemented in this codebase.** What exists is the in-app bell that polls ([ADR-0017](0017-in-app-first-phone-alerts-off.md)).

## Context
Android push needs FCM. The owner wants a $0 budget and the data to stay in Supabase Postgres.

## Decision (if push is built)
Use FCM only as the delivery pipe (free on the Spark plan, no billing account linked, no Firestore or Functions). Keep device tokens in a table in Supabase, send from the API with a service-account file named in a setting, make push a no-op when that setting is blank, and gate the client registration behind a build flag because registering without a `google-services.json` can crash the app.

## Consequences
No second database and no cost. Cost: a Firebase project and a `google-services.json` to manage, and a new table and migration. A push-enabled build was prototyped outside this codebase; none of it is here, so do not assume push exists.

## Alternatives considered
Supabase Realtime (cannot wake a closed app); OneSignal (another vendor).
