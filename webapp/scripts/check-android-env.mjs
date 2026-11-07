// Fails the Android build early if the API URL was never filled in (it would silently ship localhost).
import { readFileSync } from 'node:fs';
const env = Object.fromEntries(
  readFileSync(new URL('../.env.android', import.meta.url), 'utf8')
    .split('\n').filter((l) => l.includes('=') && !l.startsWith('#'))
    .map((l) => [l.slice(0, l.indexOf('=')).trim(), l.slice(l.indexOf('=') + 1).trim()]),
);
const url = env.VITE_API_BASE_URL || '';
if (!/^https:\/\/[^/]+/.test(url) || url.includes('YOUR-') || url.endsWith('/')) {
  console.error(`\n.env.android: VITE_API_BASE_URL must be your deployed https URL with no trailing slash (got "${url}").\n`);
  process.exit(1);
}
if (env.VITE_PUSH_ENABLED === 'true') {
  const { existsSync } = await import('node:fs');
  if (!existsSync(new URL('../android/app/google-services.json', import.meta.url))) {
    console.error('\nVITE_PUSH_ENABLED=true but android/app/google-services.json is missing.\n');
    process.exit(1);
  }
}
