from django.db import models


class ImportRun(models.Model):
    created = models.DateTimeField(auto_now_add=True)
    digest = models.CharField(max_length=64)
    rows = models.PositiveIntegerField()
    skipped = models.PositiveIntegerField()
    actor = models.CharField(max_length=150, default="CLI")


class Pipeline(models.Model):
    started = models.DateTimeField(auto_now_add=True)
    stage = models.CharField(max_length=200)
    active = models.BooleanField(default=True)
    progress = models.IntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["active"], condition=models.Q(active=True),
                                              name="single_active_pipeline")]


class Evaluation(models.Model):
    version = models.CharField(max_length=100, unique=True)
    dataset = models.ForeignKey(ImportRun, null=True, on_delete=models.PROTECT)
    metrics = models.JSONField(default=dict)
