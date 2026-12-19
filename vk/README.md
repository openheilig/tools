# vk — mining the Russian Sacred communities

**Status:** Historical survey, August 2026. Counts and access results below
describe those runs, not current service availability.
**Purpose:** Collect public VK community discussion in a local, searchable
corpus for leads on Sacred modding and world formats.

A targeted sweep of DarkMatters (the primary English forum, ~20 years indexed)
returned **zero** rows for `sectors.wldx`, `triggers.pak`, `questcode` and
`GUI_SPELL`, and exactly one for `floor.pak` — a user asking for a tool, with no
reply. The reason is documented rather than guessed: Ascaron forbade publishing
format descriptions and sent cease-and-desist letters, so the one competent
English RE crew never reached the world data.

The survey included developer groups for mods that changed world data.

| Group | id | What it is |
|---|---|---|
| `overlookers` | 76291554 | *Sacred ReBorn HD* mod + OverLookers clan. The team an English forum post credits with **altering spawn triggers**, method never published. |
| `sacred.srrp` | 21089257 | Official **developer** group of the Raven Rock global mod-patch. |
| `sacred_nl` | 191594029 | Sacred NL, a rework built on **the mmG extension**. |
| `sacredwiki` | 8640958 | Encyclopedia / club-museum. The bulk of the corpus. |
| `sacredtribute` | 209940413 | *"Collecting and preserving EVERYTHING related to the Sacred series."* |

Measured 2026-08-24: **10,472 wall posts and 52,623 topic comments** across the
five.

Examples from the parent of the tools checkout. Only `--selftest` skips
token loading and uses an in-memory database. `--search` and `--links` also
load the token before opening the local corpus.

```sh
python3 tools/vk/mine.py --all               # everything, resumable
python3 tools/vk/mine.py overlookers         # one group
python3 tools/vk/mine.py --articles          # long-form articles (run after --all)
python3 tools/vk/mine.py --links --dump      # every off-site url, by host
python3 tools/vk/mine.py --search '"floor.pak"'
python3 tools/vk/mine.py --selftest          # no token, no network
```

Measured 2026-08-25: **88,914 items and 12,913 attachments** — 10,472 posts,
25,681 comments, 52,623 topic comments, 47 topics, 91 articles.

## What is NOT collected

**Wiki pages and the Files sections — blocked in the API survey.** Neither
tested token type worked. At least **613 wiki-page links** appear in the corpus text
(`vk.com/page-8640958_44473423`, `vk.com/page-21089257_31469447`, …) and none of
that content is held. `sacredwiki` calls itself «Энциклопедия игры», so its wiki
pages may be its principal content. [session.py](session.py) contains a
separate browser-based reader using a dedicated profile and the same database.
Its presence is not evidence that these pages or files were collected.
Keep session data, downloads and the database outside this repository.

**9,292 album photos and 362 videos, by decision.**

⚠️ **TWO FALSE ZEROS, both mine, both the same bug.** The first survey read
`.get("response",{}).get("count",0)`, which turns an *error* response into a
zero, and then reported that zero as a measurement. `photos.getAll` really does
return 0 while `photos.getAlbums` reports 9,292 — but **`docs.get` never
returned 0 at all**: it answers `error 28, method is unavailable with service
token`, so the Files sections were never measured. Do not trust a zero from this
API without checking for an error first.

**Articles come from the mobile host, not the API.** `articles.get` answers
*"Unknown method passed"* and no attachment among 12,913 carries type
`article`, so the only handle is the `/@slug` urls the posts link. `vk.ru`
answers *"your browser is outdated"* and its SPA never renders server-side;
`m.vk.ru` returns the article as ordinary HTML to a plain browser user-agent.

**What a service key cannot do, verified rather than assumed:**

| Method | Answer to a service key |
|---|---|
| `groups.search` | `error 15, Access denied` — tested on two independent apps |
| `pages.get`, `pages.getTitles` | `error 28` |
| `docs.get`, `docs.getById` | `error 28` |
| `market.get` | `error 28` |

For wiki pages and files there is **no anonymous route either**, and each was
checked: the mobile host serves a login wall for `page-…` (unlike articles,
which it serves fine), a stored doc url fetched directly returns **HTTP 418**,
and the Wayback CDX index holds **zero** snapshots of `vk.com/page-<gid>*` or
`vk.com/docs-<gid>*` for any of the five groups.

**A VK ID user key does not grant access to wiki pages or files.**
The 2026-08-25 test used a user token obtained through `auth.py` (VK ID, OAuth 2.1
+ PKCE, app registered as a website with a `https://` redirect). With that token,
`users.get` returns Durov and `wall.get` on the operator's own wall returns their
156 posts. But `pages.*`, `docs.*`, `groups.*` and `account.*` all
answer **`error 1051, method is unavailable with current profile type`**, and
they answer it even for the operator's OWN documents and OWN group list. So 1051
is not a permissions-on-that-group problem; that whole family of methods is
barred to this class of token.

The cause is visible in the grant: `scope=vkid.personal_info groups` was
requested and `vkid.personal_info` was what came back. **VK ID does not grant the
classic social scopes** (`docs`, `pages`, `groups`) at all, and the flows that
used to — Authorization Code and Implicit — were disabled 25 June 2024.

**Conclusion:** neither tested API route provided wiki pages or Files.
`mine.py --wiki` and `--docs` remain in the source; obtaining a VK ID user
token alone did not make them usable.

So `--find-groups` needs `auth.py`, and even then may hit 1051. The corpus's own
cross-references turn up no sixth Sacred community, but absence of evidence is
what that is.

## The token

**A service access key worked for the survey** — verified 2026-08-24 against `wall.get`,
`board.getTopics` and `board.getComments` on these open communities. This was
worth verifying rather than assuming: VK's own docs now describe service keys as
being for *"методы, предназначенные для работы с играми и мини-приложениями"*,
and the `wall.get` method page was in maintenance when it was checked, so the
docs could not settle it.

Set `$VK_TOKEN` or point `$VK_TOKEN_FILE` at a private file. The fallback
expects a separate local workspace. Never commit a key.

## What it stores, and why in SQLite

`mine.py` fixes the `vk.sqlite` location outside this checkout. Review its
`DB` setting before use. The corpus contains other people's content and is
not ours to redistribute.

| Table | Holds |
|---|---|
| `item` | posts, comments, topics, topic comments, each with the raw JSON kept |
| `attach` | every attachment and off-site link — `type`, `ext`, `size`, `url` |
| `ft` | FTS5 index over the text, so Russian queries work |
| `state` | one row per finished page |

`attach` is separate because a failed Files query says nothing about post
attachments. `docs.get` returned an error, not zero. A 100-post sample of
`sacred.srrp` alone carried 26 links, 5
docs (`.rar`, `.torrent`) and 129 photos as post attachments. A miner that only
saved post text would have reported the groups as having no files at all.

`state` makes the run resumable at page granularity, which matters at ~700 API
calls; `SLEEP` is 0.34 s because service keys are capped at 3 requests/second.

## Reading what comes back

⚠️ **The API returns UTF-8 and is fine. The Wayback fallback is not.** Archived
`vk.com` pages serve **cp1251 bytes under a utf-8 meta tag** — decoding by the
declared charset turns every Cyrillic string into `���`. If you ever fall back to
scraping snapshots, decode `cp1251` explicitly.

⚠️ **The live site is useless without auth.** All five URLs return an SPA shell
reading `Загружается...`; `m.vk.ru` returns empty. The API is the only route, and
Wayback holds front pages only.

⚠️ This is a **research corpus, not a source of truth.** Forum claims are
documentation of behaviour, like `community/unpack-tools/` — the clean-room rule
in `AGENTS.md` applies to anything found here. A post saying how a format works
is a lead to verify against the binary, never a citation.

---
Verification: `--selftest` checks attachment storage and Cyrillic full-text
search on a synthetic post. It does not verify access or refresh survey counts.
