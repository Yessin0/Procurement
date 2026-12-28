from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class FlaggedCase(models.Model): 
    """Something an analyst must review: a single contract (source=model) or a cluster (source=cluster)."""

    class Source(models.TextChoices):
        MODEL = "model", "Model"  #model the actual value stored in db , Model the human readable label
        CLUSTER = "cluster", "Cluster" #source = models.CharField(    max_length=16,    choices=Source.choices)

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        DISMISSED = "dismissed", "Dismissed"

    source = models.CharField(max_length=16, choices=Source.choices)
    contract = models.ForeignKey("core.Contract", null=True, blank=True, on_delete=models.CASCADE, related_name="cases")
    cluster = models.ForeignKey("graph_analysis.Cluster", null=True, blank=True, on_delete=models.CASCADE, related_name="cases")
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    score = models.FloatField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    comment = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_cases")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)  #set when the object is first created (creation timestamp remain unchanged)

    @classmethod
    def protected_cases(cls):
        return cls.objects.exclude(status=cls.Status.PENDING, assignee=None, events__isnull=True, comment="")

    class Meta:
        ordering = ["-score"]   # -: descending order

    def clean(self):
        #If the source is ML, then: - A contract must exist. A cluster must not exist.
        if self.source == self.Source.MODEL and (self.contract_id is None or self.cluster_id is not None): 
            raise ValidationError("A 'model' case needs a contract and no cluster.")
        #If the source is graph analysis : A cluster must exist, A contract must not exist
        if self.source == self.Source.CLUSTER and (self.cluster_id is None or self.contract_id is not None):
            raise ValidationError("A 'cluster' case needs a cluster and no contract.")

    def __str__(self):
        return f"Case {self.pk} [{self.source}] {self.status} ({self.score:.2f})"


class Activity(models.Model):
    case = models.ForeignKey(FlaggedCase, related_name="events", on_delete=models.CASCADE)
    author = models.CharField(max_length=150)
    created = models.DateTimeField(auto_now_add=True)
    message = models.TextField()


class Watch(models.Model):
    """Keep external references so a fresh import does not silently reassign a watch."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    kind = models.CharField(max_length=8, choices=[("supplier", "Supplier"), ("buyer", "Buyer")])
    reference = models.CharField(max_length=64)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "kind", "reference"], name="personal_watch")]
