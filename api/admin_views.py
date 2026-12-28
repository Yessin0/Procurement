"""Administrator-only endpoints: pipeline status and dataset import."""
import subprocess
import sys

from django.conf import settings
from django.db import IntegrityError, connection, transaction
from ingestion.models import ImportRun, Pipeline
from ingestion.importer import validated_rows
import hashlib
import os

from django.db.models import Count
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from cases.models import FlaggedCase
from core.models import Buyer, Contract, Supplier
from graph_analysis import metrics_store
from graph_analysis.models import Cluster
from ingestion.importer import DatasetError, import_dataframe, read_dataset
from ml_pipeline import model_store
from ml_pipeline.models import Prediction

from .permissions import IsAdmin
from .queries import active_model_version

MAX_UPLOAD_BYTES = 50 * 1024 * 1024


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"

    def __init__(self, detail, code):
        super().__init__(detail, code)


class ChecksumMismatch(APIException):
    status_code = 400
    default_code = "checksum_mismatch"
    default_detail = "The file does not match the expected checksum (DATASET_SHA256)."


class ImportRequestSerializer(serializers.Serializer):
    file = serializers.FileField()
    preview = serializers.BooleanField(required=False, default=False)
    replace = serializers.BooleanField(required=False, default=False)
    force = serializers.BooleanField(required=False, default=False)


def _load(loader):
    try:
        return loader()
    except FileNotFoundError:
        return None


class AdminStatus(APIView):
    """What is in the database and which batch commands still have to run."""

    permission_classes = [IsAdmin]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        contracts = Contract.objects.count()
        version = active_model_version()
        predictions = Prediction.objects.filter(model_version=version).count() if version else 0
        clusters = Cluster.objects.count()
        counts = dict(FlaggedCase.objects.values_list("status").annotate(n=Count("id")))
        model, graph = _load(model_store.load_metrics), _load(metrics_store.load_metrics)

        train, score, graph_cmd = (
            {"title": "Train the model", "command": "python manage.py train_model"},
            {"title": "Score the contracts", "command": "python manage.py score_contracts"},
            {"title": "Compute the supplier network", "command": "python manage.py compute_graph"},
        )
        if contracts == 0:
            steps = [{"title": "Upload the dataset (form on this page)", "command": None}]
        elif model is None or model.get("n_rows") != contracts:
            steps = [train, score, graph_cmd]          # no model yet, or it was trained on other data
        elif predictions != contracts or version != str(model.get("model_version")) + "-oof":
            steps = [score, graph_cmd]
        elif clusters == 0 or graph is None:
            steps = [graph_cmd]
        else:
            steps = [{"title": "Everything is up to date", "command": None}]

        return Response({
            "protected": FlaggedCase.protected_cases().count(),
            "history": list(ImportRun.objects.order_by("-pk").values()[:12]),
            "job": Pipeline.objects.values().last(),
            "contracts": contracts, "suppliers": Supplier.objects.count(), "buyers": Buyer.objects.count(),
            "predictions": predictions, "prediction_version": version, "clusters": clusters,
            "cases": {s: counts.get(s, 0) for s in ("pending", "confirmed", "dismissed")},
            "model": {k: model.get(k) for k in ("model_version", "trained_at", "n_rows", "pr_auc_mean")} if model else None,
            "graph": {k: graph.get(k) for k in ("n_clusters", "n_windows")} if graph else None,
            "checksum_check": bool(os.getenv("DATASET_SHA256", "").strip()),
            "next_steps": steps,
        })


class AdminImport(APIView):
    """Upload the dataset CSV. Heavy computations (training, scoring, network) stay offline."""

    permission_classes = [IsAdmin]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(request=ImportRequestSerializer, responses=OpenApiTypes.OBJECT)
    def post(self, request):
        form = ImportRequestSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        upload = form.validated_data["file"]
        if upload.size > MAX_UPLOAD_BYTES:
            raise ValidationError({"file": [f"The file is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB."]})

        digest = hashlib.sha256()
        for chunk in upload.chunks():
            digest.update(chunk)
        digest = digest.hexdigest()
        upload.seek(0)
        expected = os.getenv("DATASET_SHA256", "").strip().lower()
        if expected and digest != expected:
            raise ChecksumMismatch()

        try:
            frame = read_dataset(upload)
            if form.validated_data["preview"]:
                clean = validated_rows(frame)
                return Response({"valid": len(clean), "skipped": len(frame) - len(clean),
                                 "without_buyer": int(clean.buyer_id.isna().sum()),
                                 "sample": clean[["tender_id", "country", "tender_year", "bidder_id"]].head().to_dict("records"),
                                 "missing": frame.isna().sum().loc[lambda x: x > 0].to_dict()})
            result = import_dataframe(frame, digest=digest, actor=request.user.get_username(), clear=form.validated_data["replace"],
                                      force=form.validated_data["force"])
        except DatasetError as exc:
            if exc.code in ("contracts_exist", "reviewed_cases_exist"):
                raise Conflict(str(exc), exc.code)
            raise ValidationError({"file": [str(exc)]})
        return Response({**result, "checksum": digest, "checksum_verified": bool(expected)})


class RunPipeline(APIView):
    permission_classes = [IsAdmin]

    @extend_schema(request=None, responses={202: OpenApiTypes.OBJECT})
    def post(self, request):
        try:
            with transaction.atomic():
                if connection.vendor == "postgresql":
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT pg_advisory_xact_lock(741872)")
                if Contract.objects.values("cartel_id").order_by().distinct().count() < 5:
                    raise ValidationError({"file": ["Import at least five cartel groups first."]})
                if FlaggedCase.protected_cases().filter(source="cluster").exists():
                    raise Conflict("Reviewed cluster cases prevent rebuilding.", "reviewed_cases_exist")
                job = Pipeline.objects.create(stage="Queued")
        except IntegrityError:
            raise Conflict("Analysis already running.", "busy")
        try:
            subprocess.Popen([sys.executable, "manage.py", "process_dataset", str(job.pk)],
                             cwd=settings.BASE_DIR, stdin=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError:
            job.active, job.stage = False, "Unable to start"
            job.save()
            raise
        return Response({"job": job.pk}, status=202)
