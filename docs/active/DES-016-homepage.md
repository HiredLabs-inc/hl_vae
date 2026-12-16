# DES-016: Homepage

- **Status:** In Progress
- **Area:** Frontend
- **Created:** 2026-12-15
- **Updated:** 2026-12-15
- **Related:** replaces the placeholder hero from [DES-010](../archive/DES-010-frontend-foundation-and-home-page.md). DES-013 (profile design) may later add to the author details. DES-017 (works list) fills the page that "See all approved works" leads to.

## Summary

A real homepage at `/`: what Veteran Academic Exchange is, why it exists, and
the most recent approved works with the people who wrote them. The footer says
VAE is a HiredLabs project and links to hiredlabs.org.

## Motivation / Problem

`/` shows the site name and "Placeholder tagline". A visitor can't tell what
the site is for, who runs it or what's on it.

## Goals and Non-goals

**Goals**

- Lead with the mission. That's the page's main job.
- Show recent approved works, with their authors, and link to the full list.
- Credit HiredLabs, with a link to hiredlabs.org, in the footer.
- Look academic and personal rather than corporate.
- Match the mockup approved on 2026-12-15.

**Non-goals**

- Final body copy. It's Lorem Ipsum for now; only headings, links and labels
  are real.
- The real works list (DES-017). `/works/` only loses its dummy data here.
- New profile fields, photos or service branch (DES-013).
- A logo, or a redesign of other pages beyond the shared styles below.

## Proposed Design

### Page structure

```
┌────────────────────────────────────────────────────┐
│ Veteran Academic Exchange   About Works Log in …   │  header
│                                                    │
│              Academic work by                      │  centered
│           U.S. military veterans                   │
│                 Lorem ipsum                        │
│                                                    │
│           Why the exchange exists                  │  centered
│                 Lorem ipsum                        │
│                                                    │
│                     Recent works                   │  narrower block,
│      (DM)           Title of the work              │  centered on the
│      Author         Type, date                     │  page; text inside
│      Institution                                   │  is left-aligned
│                     See all approved works         │
├────────────────────────────────────────────────────┤
│ © 2026 Veteran Academic Exchange, a HiredLabs      │  footer, ink blue
│ project                                            │
└────────────────────────────────────────────────────┘
```

On a phone, each work stacks: avatar, name, institution, title, then type and
date. The top sections stay centered.

### Text

| Where | Text |
|---|---|
| Heading | Academic work by U.S. military veterans |
| Introduction | One sentence of Lorem Ipsum |
| Second heading | Why the exchange exists |
| Mission | Two paragraphs of Lorem Ipsum |
| Works heading | Recent works |
| Works link | See all approved works (to `/works/`) |
| No approved works | One sentence of Lorem Ipsum in place of the list |
| Footer | © *year* Veteran Academic Exchange, a HiredLabs project |

In the footer, "HiredLabs" is the link, to `https://hiredlabs.org/`. It's the
only HiredLabs link on the page. The footer is in `base.html`, so it appears on
every page.

### Recent works

`home_view` passes the three newest approved works:

```python
Work.objects.filter(is_approved=True)
    .select_related("author__user", "institution", "work_type")
    .order_by("-pk")[:3]
```

`Work` records neither its submission nor its approval date, and
`published_date` is optional and may be decades old. `-pk` therefore means
"most recently submitted", with no migration.

| Element | Source | If missing |
|---|---|---|
| Avatar | Initials, from a new `Profile.initials` property | Empty circle |
| Author | `author.user.get_full_name` | "Author not named" |
| Institution | `institution.name` | Line left out |
| Title | `title`, linked to `link` | Plain text when there's no `link` |
| Type and date | `work_type.name`, `published_date` as "October 2026" | Whichever exists |

Two rules for the template:

- **Never print `work.author` or `author.user`.** Their string form is the
  username, which is the author's email address.
- **Use `.name` for institution and work type.** Their string form appends the
  database ID.

Uploaded files aren't linked. Uploads aren't served outside local development,
so a work with only a file shows a plain title until that's solved.

### Works page

"See all approved works" may lead to an empty list for now, but not to dummy
data. `works_view` stops passing `[1, 2, 3]`, and `works.html` shows its
heading and one sentence of Lorem Ipsum.

### Look

| Token | Value | Use |
|---|---|---|
| `--color-heading` (new) | `#000000` | Main heading |
| `--color-text` | `#22283a` | Body text and other headings |
| `--color-muted` | `#4c5468` | Institution |
| `--color-primary` | `#27407c` | Links, site name, author names, initials, footer background |
| `--color-link-hover` (new) | `#a83a25` | Links on hover |
| `--color-focus` (new) | `#d9573f` | Focus outline only, never text |
| `--color-avatar` (new) | `#cdddd9` | All avatar circles |
| `--color-bg` | `#ffffff` | Page and header background |

- **Type:** Newsreader for everything, in weights 400, 500 and 600, with
  Georgia as the fallback. It's served from `static/vae/fonts/` as Latin WOFF2
  files with its licence (SIL OFL), so there are no third-party requests.
- **Sizes:** body 21px; main heading 42 to 70px, depending on screen width;
  section headings 36px; work titles 28 to 36px.
- **Widths:** page 1180px, works block 920px, mission text about 34em.
- **Avatars:** 112px circles.
- **Footer:** `body` is a full-height flex column and the footer has
  `margin-top: auto`, so it sits at the bottom of short pages too.
- No images, animation or new JavaScript.

Colors, font, header and footer are shared, so every page picks them up. The
21px body size applies to the homepage only; forms and account pages keep
their current sizes.

### Files

| File | Change |
|---|---|
| `templates/index.html` | The page above |
| `templates/components/work_card.html` | New: one work, reusable by DES-017 |
| `templates/base.html` | Site name apart from the links, without the typed "\|" separators; HiredLabs link in the footer |
| `templates/works.html` | Dummy data removed |
| `static/vae/css/site.css`, `static/vae/fonts/` | Tokens, font, header, footer and homepage styles |
| `works/views.py` | `home_view` query; `works_view` without dummy data |
| `accounts/models.py` | `Profile.initials` property, no migration |

The header keeps today's rules for who sees which link. The mockup shows the
logged-out version.

## Alternatives Considered

| Option | Pros | Cons | Why not |
|---|---|---|---|
| Green hero band with work cards | Strong first impression | Looked corporate | Rejected in review |
| Notice board, ruled notebook, people-first layouts | More personality | Too playful, or too decorated | The notebook's layout and the people-first avatars were combined into this design |
| HiredLabs panel beside the mission | More visible credit | Competes with the mission | The footer is enough |
| Google Fonts | No font files in the repo | Third-party request on every visit | Self-hosting is easy |
| Add `approved_at` to `Work` | "Recent" would mean recently approved | Needs a migration and changes to approval | Belongs with the design of reviewing |

## Implementation Plan

- [x] Add the tokens, font files, header and footer styles; update `base.html`.
- [x] Add `Profile.initials` and the `home_view` query.
- [x] Build `index.html` and `components/work_card.html`.
- [x] Remove the dummy data from `works_view` and `works.html`.
- [x] Add the tests below.
- [x] Compare with the mockup at 375px and 1280px, and check other pages with
  the new shared styles.

## Testing / Verification

**Automated.** `HomeViewTests` becomes a `TestCase`, because the view now
queries the database.

- Only approved works appear, newest first, three at most.
- An author's email address never appears, including when they have no name.
- A work with no link, institution, type or date still renders.
- With no approved works, the page still renders and links to `/works/`.
- The footer links to `https://hiredlabs.org/`.
- The number of queries is the same for one work and for three.
- `/works/` no longer receives or shows the dummy numbers.

**Manual**

- `uv run python manage.py runserver`: check `/` with zero, one and three
  approved works, at 375px and 1280px, logged in and logged out.
- The footer is at the bottom of the window on a short page such as `/about/`.
- Tab through the page: focus is always visible and follows reading order.
- Messages and the profile banner still line up.

## Open Questions

None. Final copy replaces the Lorem Ipsum when it's ready and doesn't block
implementation.

## Changelog

- 2026-12-15 — Created.
- 2026-12-15 — Rewritten to match the approved mockup: centered top sections, works with avatars, Newsreader, HiredLabs credit in the footer only, Lorem Ipsum body copy, and dummy data removed from `/works/`.
- 2026-12-15 — Implemented. Newsreader ships as one variable Latin file covering all three weights. The footer's focus outline is white, because `--color-focus` is too faint on ink blue (about 2.5:1).
