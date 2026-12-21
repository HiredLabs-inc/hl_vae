"""The homepage shows recent approved works, and every page shares base.html."""

import datetime

from django.contrib.auth.models import User
from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.test import TestCase
from django.urls import reverse

from works.models import Institution, Work, WorkType

ASSETS = ["vae/css/site.css", "vae/js/site.js"]
FONT = "vae/fonts/newsreader-latin.woff2"


def make_work(title, *, first_name="Dana", last_name="Morales", **fields):
    email = f"{title.lower().replace(' ', '-')}@example.com"
    user = User.objects.create_user(
        username=email, email=email, first_name=first_name, last_name=last_name
    )
    fields.setdefault("is_approved", True)
    fields.setdefault("file", "uploads/a.pdf")
    return Work.objects.create(title=title, author=user.profile, **fields)


def file_url(work):
    return reverse("work_file", args=[work.pk])


class HomeViewTests(TestCase):
    url = reverse("home")

    def test_home_uses_base_template(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "index.html")
        self.assertTemplateUsed(response, "base.html")

    def test_assets_linked_and_found(self):
        response = self.client.get(self.url)

        for asset in ASSETS:
            with self.subTest(asset=asset):
                self.assertContains(response, static(asset))
                self.assertIsNotNone(
                    finders.find(asset), f"{asset} not found by staticfiles"
                )
        self.assertIsNotNone(finders.find(FONT))

    def test_shows_three_newest_approved_works(self):
        works = [make_work(f"Work {n}") for n in range(4)]
        make_work("Unapproved", is_approved=False)

        response = self.client.get(self.url)

        self.assertEqual(list(response.context["recent_works"]), works[:0:-1])
        self.assertNotContains(response, "Work 0")
        self.assertNotContains(response, "Unapproved")

    def test_work_details(self):
        work = make_work(
            "Field triage",
            institution=Institution.objects.create(name="Sample State"),
            work_type=WorkType.objects.create(name="Journal article"),
            published_date=datetime.date(2026, 10, 5),
        )

        response = self.client.get(self.url)

        self.assertContains(
            response,
            f'<h3><a href="{file_url(work)}">Field triage</a></h3>',
            html=True,
        )
        self.assertContains(response, ">DM</div>")
        self.assertContains(response, ">Dana Morales</p>")
        self.assertContains(response, ">Sample State</p>")
        self.assertContains(response, ">Journal article, October 2026</p>")

    def test_type_or_date_alone_has_no_comma(self):
        make_work("Typed", work_type=WorkType.objects.create(name="Thesis"))
        make_work("Dated", published_date=datetime.date(2026, 5, 1))

        response = self.client.get(self.url)

        self.assertContains(response, ">Thesis</p>")
        self.assertContains(response, ">May 2026</p>")

    def test_author_email_never_shown(self):
        make_work("Named")
        make_work("Anonymous", first_name="", last_name="")

        response = self.client.get(self.url)

        self.assertContains(response, "Author not named")
        self.assertNotContains(response, "@example.com")

    def test_work_with_only_a_title_renders(self):
        make_work("Bare", file="")

        response = self.client.get(self.url)

        self.assertContains(response, "<h3>Bare</h3>", html=True)
        self.assertNotContains(response, "View on external site")
        self.assertNotContains(response, "work-institution")
        self.assertNotContains(response, "work-meta")
        self.assertNotContains(response, "None")

    def test_title_links_to_file_without_external_link(self):
        work = make_work("Filed")

        response = self.client.get(self.url)

        self.assertContains(
            response, f'<h3><a href="{file_url(work)}">Filed</a></h3>', html=True
        )
        self.assertNotContains(response, "/media/")
        self.assertNotContains(response, "View on external site")

    def test_file_comes_before_external_link(self):
        work = make_work("Both", link="https://example.com/both")

        response = self.client.get(self.url)

        self.assertContains(
            response, f'<h3><a href="{file_url(work)}">Both</a></h3>', html=True
        )
        self.assertContains(
            response,
            '<a href="https://example.com/both" '
            'aria-label="View on external site: Both">View on external site</a>',
            html=True,
        )

    def test_title_links_to_external_site_without_file(self):
        make_work("Linked", file="", link="https://example.com/linked")

        response = self.client.get(self.url)

        self.assertContains(
            response,
            '<h3><a href="https://example.com/linked">Linked</a></h3>',
            html=True,
        )
        self.assertNotContains(response, "View on external site")

    def test_no_approved_works(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "work-card")
        self.assertContains(response, f'<a href="{reverse("works")}">See all')

    def test_footer_links_to_hiredlabs(self):
        response = self.client.get(self.url)

        self.assertContains(response, 'href="https://hiredlabs.org/"', count=1)

    def test_query_count_does_not_grow_with_works(self):
        def add_work(n):
            make_work(
                f"Work {n}",
                institution=Institution.objects.create(name=f"Institution {n}"),
                work_type=WorkType.objects.create(name=f"Type {n}"),
            )

        add_work(1)
        with self.assertNumQueries(1):
            self.client.get(self.url)
        add_work(2)
        add_work(3)
        with self.assertNumQueries(1):
            self.client.get(self.url)
