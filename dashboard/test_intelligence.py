from django.contrib.auth.models import User
from django.test import TestCase
from cases.models import Watch, FlaggedCase
from core.models import Contract, Buyer, Supplier
from ml_pipeline.models import Prediction
from .intelligence import screening, reasons, shortest_path
from .tests import user_with_role


class EvidenceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = user_with_role("investigator", "analyst")
        cls.viewer = user_with_role("reader", "viewer")
        cls.supplier = Supplier.objects.create(bidder_id="A")
        cls.buyer = Buyer.objects.create(buyer_id="Authority")
        cls.other = Supplier.objects.create(bidder_id="B")
        for i in range(6):
            cls.row = Contract.objects.create(supplier=cls.supplier, tender_id=f"award{i}", buyer=cls.buyer,
                tender_year=2017, country="country_1", lot_bids_count=1, is_cartel=True, cartel_id="private_group")
        cls.second = Contract.objects.create(supplier=cls.other, tender_id="second", buyer=cls.buyer,
            tender_year=2018, country="country_1", is_cartel=False, cartel_id="private_group")
        Prediction.objects.create(contract=cls.row, model_version="test-oof", risk_score=.85, threshold=.8,
                                  predicted_label=True, top_features=[])
        cls.url = f"/knowledge/{cls.row.pk}/"

    def setUp(self):
        self.client.force_login(self.user)

    def test_reviewer_only(self):
        self.client.force_login(self.viewer)
        for path in (self.url, "/knowledge/", "/alerts/", f"/buyers/{self.buyer.pk}/"):
            self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(self.client.post(self.url+"review/").status_code, 403)

    def test_graph_and_evidence_exclude_labels(self):
        self.assertEqual(self.client.get("/knowledge/").status_code, 200)
        response = self.client.get(self.url, {"target":"B"})
        self.assertNotContains(response, "private_group")
        self.assertNotContains(response, "is_cartel")
        self.assertEqual(len(response.context["flags"]), 5)
        self.assertContains(response, "Shortest chain uses 2 awards")
        self.assertContains(self.client.get(self.url, {"target":"B", "period":"year"}), "No link found")

    def test_missing_buyer(self):
        self.row.buyer = None
        self.assertEqual(list(reasons(self.row, screening(), None)), ["single"])
        self.row.save()
        self.assertContains(self.client.get(self.url), "buyer unavailable")

    def test_personal_watch(self):
        path = f"/watch/buyer/{self.buyer.pk}/"
        for _ in range(2):
            self.client.post(path, {"action":"add"})
        self.assertEqual(Watch.objects.count(), 1)
        self.assertContains(self.client.get("/alerts/?watched=1&rule=single"), "6 contracts")
        self.client.force_login(User.objects.create_superuser("other"))
        self.assertContains(self.client.get("/alerts/?watched=1"), "No matching alerts")
        self.client.force_login(self.user)
        self.client.post(path, {"action":"remove"})
        self.assertFalse(Watch.objects.exists())

    def test_review_reuses_case_and_report(self):
        for _ in range(2):
            self.client.post(self.url+"review/")
        case = FlaggedCase.objects.get()
        self.assertTrue(case.events.exists())
        self.assertEqual(case.assignee, self.user)
        self.assertTrue(self.client.get(f"/cases/{case.pk}/report/").content.startswith(b"%PDF"))
        self.assertEqual(self.client.post(f"/knowledge/{self.second.pk}/review/").status_code, 400)

    def test_path_uses_only_awards(self):
        self.assertEqual(shortest_path(self.supplier.pk, self.other.pk, Contract.objects.all()),
                         [Contract.objects.first().pk, self.second.pk])
