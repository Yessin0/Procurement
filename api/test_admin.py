import hashlib
import os
import tempfile
from pathlib import Path
from unittest import mock

import pandas as pd
from django.contrib.auth.models import Group, User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from api import admin_views
from cases.models import FlaggedCase
from core.models import Contract
from ingestion.importer import REQUIRED_COLUMNS


def row(**overrides):
    values = {c: 0.5 for c in REQUIRED_COLUMNS}
    values.update(persistent_id=None, tender_id="t1", lot_id=None, country="country_1", tender_year=2010,
                  buyer_id="b1", bidder_id="s1", is_cartel=1, cpv2_smp="45", cartel_id="case_1")
    values.update(overrides)
    return values


def csv_file(rows=None, drop=(), name="data.csv"):
    frame = pd.DataFrame(rows or [row(), row(tender_id="t2", bidder_id="s2", buyer_id=None, is_cartel=0)])
    return SimpleUploadedFile(name, frame.drop(columns=list(drop)).to_csv(index=False).encode(), content_type="text/csv")


class AdminApiTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()      # keeps the real model / graph metrics files out of the tests
        self.addCleanup(self.tmp.cleanup)
        env = mock.patch.dict(os.environ, {"MODEL_PATH": str(Path(self.tmp.name) / "classifier.pkl"), "DATASET_SHA256": ""})
        env.start()
        self.addCleanup(env.stop)
        settings_override = override_settings(BASE_DIR=Path(self.tmp.name))
        settings_override.enable()
        self.addCleanup(settings_override.disable)

        self.admin = User.objects.create_superuser("root", password="x")
        self.analyst = User.objects.create_user("alice", password="x")
        self.analyst.groups.add(Group.objects.get_or_create(name="analyst")[0])
        self.viewer = User.objects.create_user("victor", password="x")
        self.viewer.groups.add(Group.objects.get_or_create(name="viewer")[0])
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def post(self, file=None, **fields):
        return self.client.post("/api/admin/import/", {"file": file or csv_file(), **fields}, format="multipart")

    def test_only_administrators(self):
        for user in (self.analyst, self.viewer):
            client = APIClient()
            client.force_authenticate(user)
            self.assertEqual(client.get("/api/admin/status/").status_code, 403)
            self.assertEqual(client.post("/api/admin/import/", {"file": csv_file()}, format="multipart").status_code, 403)
        self.assertEqual(APIClient().get("/api/admin/status/").status_code, 401)
        self.assertEqual(Contract.objects.count(), 0)

    def test_status_of_an_empty_database(self):
        data = self.client.get("/api/admin/status/").data
        self.assertEqual((data["contracts"], data["predictions"], data["clusters"]), (0, 0, 0))
        self.assertIsNone(data["model"])
        self.assertIn("Upload", data["next_steps"][0]["title"])

    def test_import_then_status_lists_the_offline_steps(self):
        response = self.post()
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual((response.data["contracts"], response.data["suppliers"], response.data["buyers"]), (2, 2, 1))
        self.assertEqual((response.data["without_buyer"], response.data["positive_share"]), (1, 0.5))
        self.assertEqual(len(response.data["checksum"]), 64)
        status = self.client.get("/api/admin/status/").data
        self.assertEqual(status["contracts"], 2)
        self.assertEqual([s["command"] for s in status["next_steps"]],
                         ["python manage.py train_model", "python manage.py score_contracts", "python manage.py compute_graph"])

    def test_importing_twice_needs_replace(self):
        self.post()
        again = self.post()
        self.assertEqual((again.status_code, again.data["code"]), (409, "contracts_exist"))
        self.assertEqual(Contract.objects.count(), 2)
        replaced = self.post(replace="true")
        self.assertEqual(replaced.status_code, 200)
        self.assertEqual(Contract.objects.count(), 2)          # replaced, not doubled

    def test_reviewed_cases_need_force(self):
        self.post()
        FlaggedCase.objects.create(source="model", contract=Contract.objects.first(), score=0.9, status="confirmed")
        refused = self.post(replace="true")
        self.assertEqual((refused.status_code, refused.data["code"]), (409, "reviewed_cases_exist"))
        self.assertEqual(FlaggedCase.objects.count(), 1)
        forced = self.post(replace="true", force="true")
        self.assertEqual(forced.status_code, 200)
        self.assertEqual(FlaggedCase.objects.count(), 0)

    def test_a_bad_file_changes_nothing(self):
        self.post()
        missing = self.post(csv_file(drop=["singleb_avg"]), replace="true")
        self.assertEqual((missing.status_code, missing.data["code"]), (400, "invalid_input"))
        self.assertIn("singleb_avg", str(missing.data["errors"]))
        bad_year = self.post(csv_file([row(tender_year="soon")]), replace="true")
        self.assertEqual(bad_year.status_code, 400)
        garbage = self.post(SimpleUploadedFile("x.csv", b"\x00\x01\x02not a csv", content_type="text/csv"), replace="true")
        self.assertEqual(garbage.status_code, 400)
        self.assertEqual(Contract.objects.count(), 2)          # the existing data survived every failure

    def test_checksum_is_enforced_when_configured(self):
        good = csv_file()
        digest = hashlib.sha256(good.read()).hexdigest()
        good.seek(0)
        with mock.patch.dict(os.environ, {"DATASET_SHA256": "0" * 64}):
            wrong = self.post(good)
        self.assertEqual((wrong.status_code, wrong.data["code"]), (400, "checksum_mismatch"))
        self.assertEqual(Contract.objects.count(), 0)
        good.seek(0)
        with mock.patch.dict(os.environ, {"DATASET_SHA256": digest.upper()}):
            right = self.post(good)
            self.assertTrue(self.client.get("/api/admin/status/").data["checksum_check"])
        self.assertEqual((right.status_code, right.data["checksum_verified"]), (200, True))

    def test_size_limit(self):
        with mock.patch.object(admin_views, "MAX_UPLOAD_BYTES", 10):
            self.assertEqual(self.post().status_code, 400)
        self.assertEqual(Contract.objects.count(), 0)
    def test_empty_replacement_preserves_data(self):
        self.post()
        self.assertEqual(self.post(csv_file([row(bidder_id=None)]), replace=True).status_code, 400)
        self.assertEqual(Contract.objects.count(), 2)

    def test_invalid_label_rejected(self):
        for v in (-1, 2, 0.5):
            self.assertEqual(self.post(csv_file([row(is_cartel=v)])).status_code, 400)

    def test_preview_does_not_write(self):
        preview = self.post(preview=True)
        self.assertEqual(preview.data["valid"], 2)
        self.assertFalse(Contract.objects.exists())

    def test_new_dataset_invalidates_same_size_metrics(self):
        import json
        from ml_pipeline import model_store
        from ingestion.models import ImportRun
        self.post()
        model_store.metrics_path().write_text(json.dumps({"dataset_id": ImportRun.objects.last().pk, "n_rows": 2}))
        self.assertEqual(model_store.load_metrics()["n_rows"], 2)
        self.post(replace=True)
        with self.assertRaises(FileNotFoundError):
            model_store.load_metrics()

    def test_only_one_pipeline_and_no_replacement_while_active(self):
        from ingestion.models import Pipeline
        self.post(csv_file([row(cartel_id=str(i)) for i in range(5)]))
        with mock.patch("api.admin_views.subprocess.Popen") as launch:
            self.assertEqual(self.client.post("/api/admin/process/").status_code, 202)
            self.assertEqual(self.client.post("/api/admin/process/").status_code, 409)
            self.assertEqual(self.post(replace=True).status_code, 400)
            launch.assert_called_once()
        self.assertEqual(Pipeline.objects.count(), 1)

    def test_assigned_pending_case_protected(self):
        self.post()
        FlaggedCase.objects.create(source="model", contract=Contract.objects.first(), score=.8, assignee=self.analyst)
        self.assertEqual(self.post(replace=True).status_code, 409)
        self.assertEqual(FlaggedCase.objects.count(), 1)
