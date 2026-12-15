# DES-016: Homepage

- **Status:** Designed
- **Area:** Frontend
- **Created:** 2026-12-15
- **Updated:** 2026-12-15
- **Related:** replaces the placeholder hero from [DES-010](../archive/DES-010-frontend-foundation-and-home-page.md). DES-013 (profile design) may later add to the author details. DES-017 (works list) supplies the page that "See all approved works" leads to.

## Summary

A real homepage at `/` that explains why Veteran Academic Exchange exists,
credits it as a HiredLabs project built by a veteran in the HiredLabs program,
and shows the most recent approved works with their authors.

## Motivation / Problem

`/` shows the site name and "Placeholder tagline". A visitor can't tell what
the site is for, who runs it or what's on it.

## Goals and Non-goals

**Goals**

- A first-time visitor understands the mission. This is the page's main job.
- The page says VAE is a HiredLabs project and links to the story, on
  hiredlabs.org, of the veteran who built it.
- Recent approved works are shown, with a link to the full list.
- The look is that of an academic journal, relaxed by elements of a
  professional network: people appear beside their work.

**Non-goals**

- The `/works/` page. It still shows dummy data; that's DES-017.
- New profile fields, photos or service branch (DES-013).
- Writing or hosting the builder's story. HiredLabs publishes it.
- Naming the builder on the homepage.
- A logo, or restyling other pages beyond the shared colours, heading font,
  header and footer.

## Proposed Design

### Page structure

```
┌──────────────────────────────────────────────────────┐
│ Veteran Academic Exchange      About Works Log in …  │ header
├──────────────────────────────────────────────────────┤
│ Academic work by                        ┌───────┐    │ hero,
│ U.S. military veterans                  │ paper │    │ full-width
│ One-sentence explanation                │ + name│    │ deep green
│ [See recent works]                      └───────┘    │
├──────────────────────────────────────────────────────┤
│ Why the exchange exists         ┌──────────────────┐ │ mission,
│ Two short paragraphs            │ A HiredLabs      │ │ white
│                                 │ project + link   │ │
│                                 └──────────────────┘ │
├──────────────────────────────────────────────────────┤
│ Recent works                 See all approved works  │ works,
│ (DM) Author          Title of the work               │ light tint
│      Institution     Type, published date            │
│ … up to three                                        │
├──────────────────────────────────────────────────────┤
│ © Veteran Academic Exchange                          │ footer
└──────────────────────────────────────────────────────┘
```

Everything is left-aligned. Below about 800px wide, each two-column row stacks
in reading order, so the HiredLabs credit follows the mission.

### Copy (draft, for HiredLabs to edit)

| Where | Text |
|---|---|
| Hero heading | Academic work by U.S. military veterans |
| Hero text | Veterans study, research and write in every field. The exchange brings their work together and puts their names to it. |
| Hero button | See recent works (jumps to that section) |
| Mission heading | Why the exchange exists |
| Mission, 1 | Service gives people questions worth studying, and many veterans go on to study them. Their papers and theses end up spread across journals, libraries and hard drives, where few people connect the work to the person behind it. |
| Mission, 2 | Here, veterans can share that work under their own names. Every submission is reviewed before it appears. |
| Credit heading | A HiredLabs project |
| Credit text | Veteran Academic Exchange was built by a veteran in the HiredLabs program. |
| Credit link | Read the builder's story on hiredlabs.org |
| No works yet | The first works are on their way. Are you a veteran with a paper, thesis or article? Submit a work |

### HiredLabs credit

The story page doesn't exist yet, so its address is a setting:

- `base.py`: `HIREDLABS_STORY_URL = ""`.
- `dev.py` and `cloud.py`: `env("HIREDLABS_STORY_URL", default="")`.
- Add it to `.env.example` and to the variable catalogue in `infra/README.md`
  (optional, not secret).

`home_view` passes it to the template. While it's empty the heading and text
show without a link. It's an ordinary link that opens in the same tab.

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

Each work shows:

| Element | Source | If missing |
|---|---|---|
| Initials | new `Profile.initials` | Circle left out |
| Author | `author.user.get_full_name` | "Author not named" |
| Institution | `institution.name` | Line left out |
| Title | `title`, linked to `link` | Plain text when there's no `link` |
| Type and date | `work_type.name`, `published_date` | Whichever exists |

Two rules for the template:

- **Never print `work.author` or `author.user`.** Their string form is the
  username, which is the author's email address.
- **Use `.name` for institution and work type.** Their string form appends the
  database ID.

Uploaded files aren't linked. Uploads aren't served outside local development,
so a work with only a file shows a plain title until that's solved.

### Look

| Token | Value | Use |
|---|---|---|
| `--color-primary` | `#14504f` | Hero, footer, links, buttons, initials (was `#1f4e8c`) |
| `--color-text` | `#1c2726` | Body text |
| `--color-muted` | `#4d5f5c` | Institution, type and date |
| `--color-bg-alt` | `#f2f6f5` | Works section |
| `--color-tint` (new) | `#e6efed` | HiredLabs credit |
| `--color-border` (new) | `#d5dfdd` | Header rule, work borders |
| `--color-accent` (new) | `#e0703a` | Hero illustration and focus outline only, never text |

- **Type:** Source Serif 4 (semibold) for headings and work titles, and
  regular weight for the mission text. The system font stays for everything
  else. The font is served from `static/vae/fonts/` as a Latin WOFF2 subset
  with its licence (SIL OFL), so there are no third-party requests.
- **Illustration:** inline SVG of two sheets of paper, the front one carrying
  an author's avatar and byline. It's decorative (`aria-hidden`).
- No animation and no new JavaScript.

The variables are shared, so every page picks up the new colours.

### Files

| File | Change |
|---|---|
| `templates/index.html` | The page above |
| `templates/components/work_card.html` | New: one work, reusable by DES-017 |
| `templates/base.html` | A `main_class` block so the homepage can drop the `container` limit; messages move to their own container above `<main>`; header splits brand from links and loses the typed "\|" separators |
| `static/vae/css/site.css`, `static/vae/fonts/` | Tokens, font, homepage styles; `--max-width` goes from 60rem to 70rem |
| `works/views.py` | `home_view` as above |
| `accounts/models.py` | `Profile.initials` property, no migration |
| Settings, `.env.example`, `infra/README.md` | `HIREDLABS_STORY_URL` |

`feature/submit-a-work-ux` also edits `site.css` and `works/views.py`. Expect
small merge conflicts if it's still open.

## Alternatives Considered

| Option | Pros | Cons | Why not |
|---|---|---|---|
| Link the credit to hiredlabs.org/impact for now | A working link today | Doesn't tell the builder's story | Misleads; plain text is clearer until the page exists |
| Host the story on this site | No dependency on hiredlabs.org | Another page and its content to maintain | HiredLabs wants it on its own site |
| Author photo, headline and branch | Closer to a professional network | Needs DES-013 first | Existing data is enough to start |
| Add `approved_at` to `Work` | "Recent" would mean recently approved | Needs a migration and changes to approval | Reviewing isn't designed yet; it belongs there |
| Google Fonts | No font file in the repo | Third-party request on every visit | Self-hosting is easy |

## Implementation Plan

- [ ] Add the colour tokens, font files and header and footer styles; update `base.html`.
- [ ] Add `HIREDLABS_STORY_URL` to settings, `.env.example` and `infra/README.md`.
- [ ] Add `Profile.initials` and the `home_view` query.
- [ ] Build `index.html` and `components/work_card.html`.
- [ ] Add the tests below.
- [ ] Check at 375px and 1280px, and check other pages with the new colours.

## Testing / Verification

**Automated.** `HomeViewTests` becomes a `TestCase`, because the view now
queries the database.

- Only approved works appear, newest first, three at most.
- An author's email address never appears, including when they have no name.
- A work with no link, institution, type or date still renders.
- With no approved works, the empty message and submit link appear.
- The credit text always appears; the link appears only when
  `HIREDLABS_STORY_URL` is set.
- The number of queries is the same for one work and for three.

**Manual**

- `uv run python manage.py runserver`: check `/` with zero, one and three
  approved works, at 375px and 1280px, logged in and logged out.
- Tab through the page: focus is always visible and follows reading order.
- Log in and check that messages and the profile banner still line up.

## Open Questions

- **Story page:** when will it be published on hiredlabs.org, and at what
  address? Has the builder agreed to it? The homepage can ship first.
- **Works list:** should the homepage wait for DES-017? Until then "See all
  approved works" leads to dummy data. Recommendation: don't promote the
  homepage beyond stage before DES-017.
- **Copy:** does HiredLabs approve the draft text?

## Changelog

- 2026-12-15 — Created.
