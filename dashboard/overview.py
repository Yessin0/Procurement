"""Filtered dashboard aggregates. Cluster cases have no country or award year."""
from django.db.models import Count, Q
from api.queries import active_model_version
from cases.models import FlaggedCase
from core.models import Contract
from ml_pipeline.models import Prediction

BANDS = [("Critical", .9), ("High", .75), ("Medium", .5), ("Low", 0)]


def overview(request):
    base = Contract.objects.all()
    rows = base
    filters, params = [], {}
    for name, field in [("country", "country"), ("year", "tender_year")]:
        values = [str(v) for v in base.order_by(field).values_list(field, flat=True).distinct()]
        selected = request.GET.get(name, "")
        if selected in values:
            rows = rows.filter(**{field: selected})
            params[name] = selected
        filters.append((name, values, selected))

    cases = FlaggedCase.objects.all()
    if params:
        cases = cases.filter(contract__in=rows)
    pending = cases.filter(status="pending")
    queue = pending.select_related("contract__supplier", "cluster").order_by("-score", "id")[:6]
    totals = rows.aggregate(contracts=Count("pk"), suppliers=Count("supplier", distinct=True),
                            buyers=Count("buyer", distinct=True))
    counts = [("Contracts", totals["contracts"]), ("Suppliers", totals["suppliers"]),
              ("Known buyers", totals["buyers"]), ("Flagged cases", cases.count()),
              ("Pending review", pending.count())]
    flagged = cases.filter(contract__isnull=False)
    def groups(key):
        return list(flagged.values_list("contract__" + key).annotate(n=Count("id"))
                    .order_by("-n", "contract__" + key)[:7])
    trend = list(rows.values("tender_year").annotate(
        total=Count("pk", distinct=True), flagged=Count("cases"),
        confirmed=Count("cases", filter=Q(cases__status="confirmed")),
        dismissed=Count("cases", filter=Q(cases__status="dismissed"))).order_by("tender_year"))
    scores = Prediction.objects.filter(model_version=active_model_version(), contract__in=rows)
    limits = [None] + [n for _, n in BANDS]
    stats = scores.aggregate(**{
        name: Count("pk", filter=Q(risk_score__gte=n) & (Q(risk_score__lt=limits[i]) if i else Q()))
        for i, (name, n) in enumerate(BANDS)})
    return dict(filters=filters, filtered=bool(params), counts=[(key, f"{n:,}") for key, n in counts],
                queue=queue, countries=groups("country"), sectors=groups("cpv2"), trend=trend,
                bands=[(key, stats[key]) for key, _ in BANDS], scored=sum(stats.values()))
