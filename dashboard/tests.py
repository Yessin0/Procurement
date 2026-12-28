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
    def test_contract_explorer_and_exports(self):
        from io import BytesIO
        from openpyxl import load_workbook
        self.client.force_login(self.analyst)
        self.assertContains(self.client.get("/contracts/?year=2010&q=S1"), "t1")
        self.assertContains(self.client.get(f"/suppliers/{self.case.contract.supplier_id}/"), "Supplier S1")
        self.assertEqual(self.client.get("/contracts/?risk=nan").status_code, 400)
        self.assertTrue(self.client.get("/contracts/?export=pdf").content.startswith(b"%PDF"))
        book = load_workbook(BytesIO(self.client.get("/contracts/?export=xlsx").content))
        self.assertEqual(book.active["A2"].value, "t1")

    def test_viewer_cannot_export(self):
        self.client.force_login(self.viewer)
        self.assertEqual(self.client.get("/contracts/?export=xlsx").status_code, 403)

    def test_assignment_and_review_history(self):
        self.client.force_login(self.analyst)
        path = f"/cases/{self.case.pk}/"
        self.assertEqual(self.client.post(path, {"owner": self.viewer.pk}).status_code, 400)
        self.client.post(path, {"owner": self.analyst.pk, "note": "Check buyers"})
        self.client.patch("/api" + path, {"status":"dismissed"}, content_type="application/json")
        self.case.refresh_from_db()
        self.assertEqual(self.case.assignee, self.analyst)
        self.assertEqual(self.case.events.count(), 2)

    def test_scoped_overview_excludes_clusters(self):
        self.client.force_login(self.analyst)
        FlaggedCase.objects.create(source="cluster", cluster=self.cluster, score=0.7)
        self.assertEqual(len(self.client.get("/").context["queue"]), 2)
        scoped = self.client.get("/?country=country_1&year=2010")
        self.assertEqual(len(scoped.context["queue"]), 1)
        self.assertEqual(scoped.context["trend"][0]["flagged"], 1)

    def test_directory_permissions_and_counts(self):
        for path in ("/buyers/", "/suppliers/"):
            self.client.force_login(self.viewer)
            self.assertEqual(self.client.get(path).status_code, 403)
            self.client.force_login(self.analyst)
            self.assertEqual(self.client.get(path).status_code, 200)
        self.assertContains(self.client.get("/suppliers/?q=S1"), "S1")

    def test_score_band_matches_overview(self):
        from ml_pipeline.models import Prediction
        self.client.force_login(self.analyst)
        Prediction.objects.create(contract=self.case.contract, risk_score=.75, predicted_label=False,
                                  threshold=.8, model_version="sample-oof", top_features=[])
        self.assertEqual(dict(self.client.get("/").context["bands"])["High"], 1)
        self.assertEqual(self.client.get("/contracts/?band=High").context["results"].paginator.count, 1)
        self.assertEqual(self.client.get("/contracts/?band=Medium").context["results"].paginator.count, 0)
