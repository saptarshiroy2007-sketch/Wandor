# Wandor dashboard redesign implementation

- Added a premium editorial dashboard visual system based on the approved light/dark concepts: warm ivory surfaces, charcoal navigation, deep red accents, soft geometric background details, rounded elevated panels, and serif display headings.
- Added a desktop left navigation rail and mobile top bar + bottom navigation.
- Added responsive role-specific dashboard hero sections and metric cards for teachers, students, parents, and institute admins, using existing application data rather than fabricated live metrics.
- Added a persistent light/dark theme control to the desktop rail and mobile header. It uses the existing `wandor_theme` preference and `data-theme="dark"` mechanism.
- Existing API calls, role guards, and dashboard actions were retained.

## Verification

A production build was attempted, but dependency installation did not complete in this environment (`vite: not found` after `npm ci` timed out). The source changes are packaged, but a successful TypeScript/Vite build has **not** been verified. Run `cd webapp && npm ci && npm run build` in a network-enabled environment before deployment.
