# ADR-0015: Uploaded files are private; hand out expiring signed links

**Status:** Accepted

## Context
Test papers and profile photos were served from a public `/uploads` mount, so anyone with a URL could read them, and local disk is lost on redeploy.

## Decision
`/uploads` is no longer a public mount. The database keeps a plain reference (`/uploads/<uuid>.<ext>`) on both backends. `services/storage.py::signed_url()` makes an expiring link on the way out (`UPLOAD_URL_TTL_SECONDS`, default 1 hour): an HMAC link for local files (key derived from `JWT_SECRET`) or a presigned GET for a private S3-compatible bucket. Production uses `STORAGE_BACKEND=s3`.

## Consequences
A leaked URL stops working after an hour and the bucket is never public. Cost: clients must handle expiry (the test page renews its link by resuming the attempt); a signed link is still usable by whoever holds it until it expires; presigned links against Supabase Storage are unverified.

## Alternatives considered
A public bucket (rejected); proxying every file through the API (rejected for cost and speed); long-lived links (rejected).
