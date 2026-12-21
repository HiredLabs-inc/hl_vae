# DES-018: Store and serve uploaded files

- **Status:** Designed
- **Area:** Works, Infrastructure
- **Created:** 2026-12-21
- **Updated:** 2026-12-21
- **Related:** adds the media bucket that [DES-006](../archive/DES-006-static-files.md) and [DES-008](../archive/DES-008-gcp-infrastructure.md) left for the first feature with uploads. Lifts the limit noted in [DES-016](../active/DES-016-homepage.md) that uploaded files aren't linked.

## Summary

Keep uploaded works in a private Google Cloud Storage bucket on stage, and open
them through a Django view that checks who's asking. Approved works are open to
everyone; unapproved ones only to their author and reviewers.

## Motivation / Problem

Submitting a work requires a file, but outside local development that file can't
be opened, and on stage it can't be stored either:

- **No route.** `hl_vae/urls.py` serves `/media/` with Django's `static()`
  helper, which returns no routes when `DEBUG` is off. WhiteNoise serves only
  collected static files.
- **No links.** The site never links to `Work.file`, so reviewers can't open the
  work they're reviewing.
- **No writable storage.** `MEDIA_ROOT` is `/app/media`. In the image, `/app`
  belongs to root and the app runs as `app`, so saving a file should fail with a
  `PermissionError` and the submission with a 500. This comes from reading the
  `Dockerfile`; it hasn't been reproduced on stage.
- **No lasting storage.** A writable folder wouldn't fix it. Cloud Run's disk is
  lost when an instance stops and isn't shared between instances, and stage runs
  zero to three of them.

## Goals and Non-goals

**Goals**

- Uploaded files survive deploys and restarts, and every instance sees them.
- Only people allowed to see a work can open its file.
- Reviewers and readers can open the file from the pages that list works.
- Uploads are limited to PDFs of up to 25 MB.
- Local development and tests need no Google Cloud access.

**Non-goals**

- The review and approval flow itself.
- Virus scanning, previews, text extraction or full-text search.
- Replacing a submitted file, or deleting files when a work is deleted. Django
  leaves the file behind; cleaning up needs its own design.
- Uploads larger than Cloud Run's 32 MiB request limit.
- A prod environment or a CDN.

## Proposed Design

### How a file is opened

```
Browser ── GET /works/12/file/ ──► Django: may this person see work 12?
                                     ├─ no  ─► 404
                                     └─ yes ─► 302 to work.file.url
                                                 ├─ stage: signed link, 5 minutes ─► private bucket
                                                 └─ local: /media/uploads/… ─► runserver
```

The view is the same everywhere; only the storage behind `work.file.url`
differs. The file doesn't pass through Django on stage, so slow downloads don't
hold any of gunicorn's 8 threads.

### Who can open a file

| Visitor | Approved work | Unapproved work |
|---|---|---|
| Anyone, logged in or not | Yes | 404 |
| The work's author | Yes | Yes |
| Users with `works.review_work` | Yes | Yes |

A refusal is a 404, not a 403, so it doesn't reveal that the work exists.
`submit_a_work_done_view` already does this.

The rule lives on the model, so other views can reuse it:

```python
# works/models.py, on Work
def file_visible_to(self, user):
    """Whether `user`, who may be anonymous, can open the uploaded file."""
    return (
        self.is_approved
        or self.author.user_id == user.pk
        or user.has_perm("works.review_work")
    )
```

```python
# works/views.py, routed at works/<int:pk>/file/ as "work_file"
@require_safe
@never_cache
def work_file_view(request, pk):
    """Redirect to a work's uploaded file, if the visitor may see it."""
    work = get_object_or_404(Work.objects.select_related("author"), pk=pk)
    if not work.file or not work.file_visible_to(request.user):
        raise Http404
    return redirect(work.file.url)
```

`never_cache` matters: a cached redirect would point at an expired link.

A signed link works for anyone who has it until it expires. Five minutes is
enough to start a download and limits how far a forwarded link travels.
Withdrawing approval stops new links at once and old ones within five minutes.

### Storage settings

`base.py` keeps `FileSystemStorage` as the default, so dev, test and build don't
change. `cloud.py` replaces only the `default` entry:

```python
# cloud.py
STORAGES = {
    **STORAGES,
    "default": {
        "BACKEND": "storages.backends.gcloud.GoogleCloudStorage",
        "OPTIONS": {
            "bucket_name": env("GCP_MEDIA_BUCKET"),
            "file_overwrite": False,
            "expiration": timedelta(minutes=5),
            "iam_sign_blob": True,
        },
    },
}
```

- **`file_overwrite: False` is required.** The default is `True`, so two people
  uploading `paper.pdf` would leave both works with the second file.
- **`iam_sign_blob: True`** signs links through Google's IAM API. The app has no
  service account key, and this avoids creating one.
- **New dependency:** `django-storages[google]>=1.14.6,<2`.
- **`GCP_MEDIA_BUCKET`** goes in the `vae-stage-app-env` secret with the other
  `GCP_*` values and is required. A missing value stops the revision from
  starting, as with every other required setting.

### Infrastructure

Added to `infra/terraform/modules/vae-env`:

| Resource | Setting |
|---|---|
| `storage.googleapis.com` | Added to the enabled APIs |
| Bucket `<project_id>-media` (`hl-vae-stage-media`) | Same region as the app, uniform access, public access prevention enforced |
| `roles/storage.objectUser` on that bucket | For the runtime service account only |
| `roles/iam.serviceAccountTokenCreator` on the runtime service account | Granted to itself, so it can sign links |
| Output `media_bucket` | The value for `GCP_MEDIA_BUCKET` |

Google Cloud Storage keeps deleted files for seven days by default, which covers
accidental deletion. The bucket isn't destroyed by Terraform while it holds files.

### Upload checks

`WorkForm.clean_file` rejects a new upload unless:

- its name ends in `.pdf` and its content starts with `%PDF-`;
- it's 25 MB or smaller.

The help text becomes "The full text of your work, as a PDF of up to 25 MB."
and the file picker offers only PDFs. The signature check catches wrong files; it
doesn't prove that a PDF is safe. Requests over 32 MiB are refused by Cloud Run
before Django sees them, so those users get Google's error page, not ours.

Files added in Django admin skip these checks, because admin doesn't use
`WorkForm`. Admin's own file link uses `work.file.url`, so it works on stage too.

### Links on the site

- **`components/work_card.html`:** a "Read the paper (PDF)" link below the type
  and date. The homepage, `/works/` and `/reviewer/` all use this card, so all
  three get it. The title keeps linking to the external `link` when there is one.
- **`submit_a_work_done.html`:** a "File" row, so authors can check what they
  sent.

Templates link to the `work_file` URL, never to `work.file.url`. Otherwise every
card would make a signing request, and the links would expire on open pages.

### Files

| File | Change |
|---|---|
| `works/models.py` | `Work.file_visible_to`, no migration |
| `works/views.py`, `hl_vae/urls.py` | `work_file_view` and its route |
| `works/forms.py` | `clean_file`, help text, PDF-only picker |
| `templates/components/work_card.html`, `templates/submit_a_work_done.html` | Links to the file |
| `hl_vae/settings/cloud.py` | `default` storage |
| `pyproject.toml`, `uv.lock` | `django-storages[google]` |
| `infra/terraform/modules/vae-env/` | Bucket, API, roles, output |
| `infra/README.md` | `GCP_MEDIA_BUCKET` in the variable catalogue; the bucket in the resource list |

## Alternatives Considered

| Option | Pros | Cons | Why not |
|---|---|---|---|
| Public bucket | Simplest links, no signing | Anyone with the URL can read unapproved works | Breaks the access rule |
| Stream files through Django | No signing role; no shareable link | Each download holds one of 8 threads for as long as it takes | Signed links cost one extra role |
| Mount the bucket as a folder on Cloud Run | No new Python dependency | Django still has to serve the files; network storage behaves unlike a real disk | Solves storage but not serving |
| Turn on Django's `static()` route on stage | One-line change | Not meant for production, has no access check, and files still disappear | Fixes neither storage nor access |
| Store files in Postgres | One backup covers everything | Grows a very small database quickly | Wrong tool for files |
| Service account key for signing | No signing API call | A long-lived secret to store and rotate | The project uses no keys |

## Implementation Plan

- [ ] Check stage logs for a `PermissionError` on `/submit_a_work/`, and list any
  works there whose files are missing.
- [ ] Terraform: API, bucket, roles and output.
- [ ] Add `django-storages[google]` and the `cloud.py` storage; update the
  settings tests and `infra/README.md`.
- [ ] Add `file_visible_to`, `work_file_view` and the route.
- [ ] Add the upload checks and the links.
- [ ] Add the tests below.

**Rollout order on stage**, done by a human. The new revision won't start if the
second step is skipped:

1. Apply `infra/terraform/envs/stage`.
2. Add `GCP_MEDIA_BUCKET` to the secret.
3. Deploy by merging to `staging`.

## Testing / Verification

**Automated**

- `work_file_view`: every cell of the access table, plus a missing work. Allowed
  requests redirect to the file's URL; refused ones get a 404.
- The redirect can't be cached, and `POST` is refused.
- `WorkForm`: accepts a PDF; rejects a wrong extension, a renamed non-PDF and a
  file over 25 MB.
- The work card and confirmation page link to `work_file`, not to `/media/`.
- `cloud.py`: uses the bucket from the secret, doesn't overwrite files, signs
  through IAM, and fails at import without `GCP_MEDIA_BUCKET`.
- `test_static_settings_come_from_base` compares all of `STORAGES`, so it will
  fail for `cloud.py`. Change it to compare only the `staticfiles` entry.

**Manual, on stage**

- Submit a PDF, then open it as its author and as a reviewer.
- Open the same address logged out: 404. Approve the work and try again: it opens.
- Upload two different files with the same name: each work keeps its own.
- Deploy again: the files still open.
- Open a signed link after five minutes, and the bucket address without a
  signature: both are refused.

## Open Questions

Merging this document accepts the proposed answers.

- **Should approved files be open to everyone?** Proposed: yes, without logging
  in. The alternative is to require an account.
- **Is PDF the only format?** Proposed: yes, since every browser opens it.
  Accepting Word files too would need another check and different link text.

## Changelog

- 2026-12-21 — Created.
