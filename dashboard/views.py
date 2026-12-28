from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Avg, Count, F, Q, Max, Min
from django.shortcuts import redirect
from django.http import HttpResponseBadRequest
from core.models import Buyer, Contract, Supplier
from cases.models import Watch
from api.queries import annotate_contracts, active_model_version
from .reports import export
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render
from django.views.decorators.csrf import ensure_csrf_cookie

from api.permissions import user_role
from cases.models import FlaggedCase
from graph_analysis.models import Cluster

REVIEW_ROLES = ("admin", "analyst")          # may see cases, clusters and review them
ALL_ROLES = ("admin", "analyst", "viewer")   # viewers only see the KPI, model and network-validation pages


def page(*allowed):
    """Login required + role check. ensure_csrf_cookie lets the page JavaScript send the CSRF token
    that Django's session authentication requires for PATCH requests."""
    def decorator(view):
        @login_required
        @ensure_csrf_cookie
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            role = user_role(request.user)
            if role not in allowed:
                return render(request, "dashboard/forbidden.html", {"role": role, "can_review": False}, status=403)
            request.dashboard_role = role
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


def context(request, name, **extra):
    role = request.dashboard_role
    sections = dict(home="Overview", alerts="Risk alerts", cases="Investigations", suppliers="Suppliers",
                    buyers="Public buyers", model="Model performance", graph="Network analysis",
                    knowledge="Knowledge graph", data="Data management", contracts="Contracts")
    title = "Watchlist" if name == "alerts" and request.GET.get("watched") else sections.get(name, name.title())
    return {"section": title, "role": role, "page": name, "can_review": role in REVIEW_ROLES, **extra}


@page(*ALL_ROLES)
def home(request):
    from .overview import overview
    return render(request, "dashboard/home.html", context(request, "home", **overview(request)))


@page(*REVIEW_ROLES)
def cases(request):
    return render(request, "dashboard/cases.html", context(request, "cases"))


@page(*REVIEW_ROLES)
def case_detail(request, pk):
    case = get_object_or_404(FlaggedCase, pk=pk)
    users = [u for u in get_user_model().objects.filter(is_active=True).prefetch_related("groups")
             if user_role(u) in REVIEW_ROLES]
    if request.method == "POST":
        owner = request.POST.get("owner", "")
        selected = next((u for u in users if str(u.pk) == owner), None)
        if owner and not selected:
            return HttpResponseBadRequest("Unknown reviewer")
        with transaction.atomic():
            case.assignee = selected
            case.save(update_fields=["assignee"])
            case.events.create(author=request.user.get_username(),
                               message=f"Assigned to {selected or 'nobody'}. " + request.POST.get("note", "")[:2000])
        return redirect("case_detail", pk=pk)
    return render(request, "dashboard/case_detail.html", context(request, "cases", case=case, users=users))


@page(*ALL_ROLES)
def model_page(request):
    from collections import Counter
    from ml_pipeline.models import Prediction
    # Aggregate only stored explanations on flagged contracts. Never evaluate a model in a view.
    rows = Prediction.objects.filter(model_version=active_model_version(),
                                     contract__cases__isnull=False).order_by().values_list("top_features", flat=True)
    impacts = Counter()
    count = 0
    for features in rows.iterator():
        if features:
            count += 1
            for feature in features:
                impacts[feature["feature"]] += abs(feature["impact"])
    summary = [(name, total / count) for name, total in impacts.most_common(8)]
    return render(request, "dashboard/model.html", context(request, "model", importance=summary, explained=count))


@page(*ALL_ROLES)
def graph_page(request):
    return render(request, "dashboard/graph.html", context(request, "graph"))


@page(*REVIEW_ROLES)
def cluster_detail(request, pk):
    cluster = get_object_or_404(Cluster, pk=pk)
    return render(request, "dashboard/cluster.html", context(request, "graph", cluster=cluster))



@page("admin")
def data_page(request):
    return render(request, "dashboard/data.html", context(request, "data"))

@page(*REVIEW_ROLES)
def contracts(request, pk=None, buyer_pk=None):
    buyer = get_object_or_404(Buyer, pk=buyer_pk) if buyer_pk else None
    supplier = get_object_or_404(Supplier, pk=pk) if pk else None
    rows = annotate_contracts(Contract.objects.select_related("supplier", "buyer"), active_model_version())
    timeline = []
    entity = supplier or buyer
    kind = "supplier" if supplier else "buyer"
    watched = bool(entity and Watch.objects.filter(user=request.user, kind=kind, reference=str(entity)).exists())
    if entity:
        rows = rows.filter(**{kind: entity})
        timeline = rows.values("tender_year").annotate(mean=Avg("risk_score"), total=Count("id")).order_by("tender_year")
    partners, linked = [], []
    if entity:
        others = Buyer if supplier else Supplier
        partners = others.objects.filter(**{"contracts__" + kind: entity}).annotate(n=Count("contracts")).order_by("-n", "pk")[:6]
        linked = FlaggedCase.objects.filter(**{"contract__" + kind: entity})
    filters = []
    for name, key in [("country", "country"), ("year", "tender_year"), ("sector", "cpv2")]:
        value = request.GET.get(name)
        options = Contract.objects.order_by(key).values_list(key, flat=True).distinct()
        choices = [{"label": str(v), "selected": str(v) == value} for v in options if v]
        filters.append((name, choices))
        if value:
            if not any(v["selected"] for v in choices):
                return HttpResponseBadRequest("Invalid filter")
            rows = rows.filter(**{key: value})
    term = request.GET.get("q", "").strip()
    if term:
        rows = rows.filter(Q(tender_id__icontains=term) | Q(supplier__bidder_id__icontains=term)
                           | Q(buyer__buyer_id__icontains=term))
    if request.GET.get("risk"):
        try:
            risk = float(request.GET["risk"])
            if not 0 <= risk <= 1:
                raise ValueError
        except ValueError:
            return HttpResponseBadRequest("Invalid risk")
        rows = rows.filter(risk_score__gte=risk)
    from .overview import BANDS
    band = request.GET.get("band")
    for index, (name, start) in enumerate(BANDS):
        if band == name:
            rows = rows.filter(risk_score__gte=start)
            if index:
                rows = rows.filter(risk_score__lt=BANDS[index - 1][1])
    if request.GET.get("flagged"):
        rows = rows.filter(case_status__isnull=False)
    ordering = {"risk": F("risk_score").desc(nulls_last=True), "year": "-tender_year",
                "supplier": "supplier__bidder_id", "tender": "tender_id"}
    rows = rows.order_by(ordering.get(request.GET.get("sort"), ordering["risk"]), "id")
    if request.GET.get("export") in ("pdf", "xlsx"):
        return export(rows, request.GET["export"])
    query = request.GET.copy()
    query.pop("page", None)
    results = Paginator(rows.prefetch_related("cases"), 25).get_page(request.GET.get("page"))
    return render(request, "dashboard/contracts.html", context(request, kind + "s" if entity else "contracts", results=results,
                  query=query.urlencode(), filters=filters, supplier=supplier, buyer=buyer, timeline=list(timeline), partners=partners, linked=linked,
                  entity=entity, kind=kind, watched=watched, bands=BANDS))


@page(*REVIEW_ROLES)
def directory(request, kind):
    supplier = kind == "supplier"
    model, key, partner = ((Supplier, "bidder_id", "buyer") if supplier else (Buyer, "buyer_id", "supplier"))
    rows = model.objects.filter(**{key + "__icontains": request.GET.get("q", "").strip()}).annotate(
        total=Count("contracts"), partners=Count("contracts__" + partner, distinct=True),
        first=Min("contracts__tender_year"), last=Max("contracts__tender_year"))
    rows = rows.order_by(key) if request.GET.get("sort") == "name" else rows.order_by("-total", key)
    query = request.GET.copy()
    query.pop("page", None)
    results = Paginator(rows, 30).get_page(request.GET.get("page"))
    return render(request, "dashboard/directory.html", context(request, kind + "s", kind=kind,
                  query=query.urlencode(), results=results))
