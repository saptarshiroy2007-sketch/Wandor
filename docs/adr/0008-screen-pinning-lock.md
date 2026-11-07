# ADR-0008: Screen pinning that flags, not prevents

**Status:** Accepted (design only: the plugin source exists, the Android project that would use it does not yet)

## Context
Teachers want locked tests, but a phone is the student's own device and true lockdown needs device-owner (MDM) setup.

## Decision
Use Android screen pinning from the plugin. Leaving the app is detected and posted as a flag on the attempt. It does not claim to prevent cheating.

## Consequences
Works on any phone with no admin setup, and gives the teacher evidence. Cost: a determined student can exit. Honest wording matters in the UI.

## Alternatives considered
Device-owner / kiosk mode (needs MDM, kills adoption); doing nothing (loses the headline feature).
