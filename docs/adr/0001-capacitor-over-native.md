# ADR-0001: Use Capacitor, not a native Android app

**Status:** Accepted

## Context
Wandor needs a web app and an Android app. Two codebases would double the work for a very small team.

## Decision
Wrap the same React build in Capacitor 6. The only native code is a small plugin (`LockTaskPlugin`, source in `webapp/android-plugin-src`, currently Kotlin) for screen pinning.

## Status note
The Capacitor config and plugin source exist, but the Android project has **not been generated** yet, so today only the web app runs.

## Consequences
One codebase, one release of UI logic. Cost: WebView performance, and each web change needs a rebuild and `cap sync` before it reaches the app. Anything needing deep native features must go through a plugin.

## Alternatives considered
Native Kotlin app (rejected: cost); React Native / Flutter rewrite (rejected: throws away the working web UI).
