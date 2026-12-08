# Wordrise website

The public pages for Wordrise: home and support, privacy policy, terms.
Served by GitHub Pages at https://wordrise.askarilabs.com.
Generated from infra/pages in the (private) game repo; edit there, then copy here.

## Puzzle content

`/content` is read by the app (`content/manifest.json`, then `content/vN/...`).
The "Publish puzzle content" workflow runs daily and publishes every past
month, the current month and one month ahead from the encrypted schedule in
`content-src/` (`tools/publish_content.py`, key in the `SCHEDULE_KEY` secret).
`content-src/` is filled from the private game repo with
`make sync-site-content`; don't edit it by hand.
