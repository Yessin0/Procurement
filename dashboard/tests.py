import json

from django.contrib.auth.models import Group, User
from django.test import Client, TestCase

from cases.models import FlaggedCase
from core.models import Contract, Supplier
from graph_analysis.models import Cluster


def user_with_role(name, role):
    user = User.objects.create_user(name, password="pw12345!")
    if role:
        user.groups.add(Group.objects.get_or_create(name=role)[0])
    return user


class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.analyst = user_with_role("alice", "analyst")
        cls.viewer = user_with_role("victor", "viewer")
        cls.nobody = user_with_role("nobody", None)
        supplier = Supplier.objects.create(bidder_id="S1")
        contract = Contract.objects.create(tender_id="t1", country="country_1", tender_year=2010, supplier=supplier,
                                           is_cartel=True, cartel_id="case")
        cluster = Cluster.objects.create(year_from=2010, year_to=2011, size=3, density=1.0, n_contracts=3, n_buyers=1)
        cls.case = FlaggedCase.objects.create(source="model", contract=contract, score=0.9)
        cls.cluster = cluster

    def test_login_is_required(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith("/login/"))

    def test_login_and_logout_flow(self):
        self.assertEqual(self.client.get("/login/").status_code, 200)
        bad = self.client.post("/login/", {"username": "alice", "password": "wrong"})
        self.assertContains(bad, "Wrong username or password")
        good = self.client.post("/login/", {"username": "alice", "password": "pw12345!"})
        self.assertRedirects(good, "/", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/").status_code, 200)
        out = self.client.post("/logout/")
        self.assertEqual(out.status_code, 302)
        self.assertEqual(self.client.get("/").status_code, 302)

    def test_analyst_can_open_every_page(self):
        self.client.force_login(self.analyst)
        for url in ("/", "/cases/", f"/cases/{self.case.pk}/", "/model/", "/graph/", f"/clusters/{self.cluster.pk}/"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
        self.assertContains(self.client.get("/"), 'href="/cases/"')
        self.assertContains(self.client.get(f"/cases/{self.case.pk}/"), f'data-case-id="{self.case.pk}"')
        self.assertContains(self.client.get("/graph/"), 'data-can-review="1"')

    def test_viewer_sees_only_the_metric_pages(self):
        self.client.force_login(self.viewer)
        for url in ("/", "/model/", "/graph/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        for url in ("/cases/", f"/cases/{self.case.pk}/", f"/clusters/{self.cluster.pk}/"):
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.assertNotContains(self.client.get("/"), 'href="/cases/"')
        self.assertContains(self.client.get("/graph/"), 'data-can-review="0"')

    def test_user_without_a_role_is_told_why(self):
        self.client.force_login(self.nobody)
        response = self.client.get("/")
        self.assertContains(response, "no role yet", status_code=403)

    def test_missing_objects_are_404(self):
        self.client.force_login(self.analyst)
        self.assertEqual(self.client.get("/cases/99999/").status_code, 404)
        self.assertEqual(self.client.get("/clusters/99999/").status_code, 404)

    def test_review_from_the_browser_needs_and_accepts_the_csrf_token(self):
        """The page JavaScript sends the session cookie + X-CSRFToken; DRF enforces CSRF for session logins."""
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.analyst)
        page = browser.get(f"/cases/{self.case.pk}/")
        token = page.cookies["csrftoken"].value
        url = f"/api/cases/{self.case.pk}/"
        body = json.dumps({"status": "confirmed", "comment": "ok"})

        self.assertEqual(browser.patch(url, body, content_type="application/json").status_code, 403)
        done = browser.patch(url, body, content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(done.status_code, 200)
        self.assertEqual(done.json()["reviewed_by"], "alice")