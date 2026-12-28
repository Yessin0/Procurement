"""Read-only screening and relationship queries over the imported awards."""
from collections import Counter, defaultdict, deque

from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F, Q
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from api.queries import active_model_version, annotate_contracts
from cases.models import FlaggedCase, Watch
from core.models import Buyer, Contract, Supplier
from graph_analysis.models import Cluster
from ml_pipeline.models import Prediction
from .views import REVIEW_ROLES, context, page
from .reports import case_pdf


RULES = {
    "single": "One bid recorded",
    "repeat": "Repeated awards",
    "share": "Buyer concentration",
    "dependence": "Supplier dependence",
    "model": "Above model cutoff",
}


def screening():
    # Full-sample context, independent of display filters. Never fed back into model training.
    pairs, suppliers, buyers = Counter(), Counter(), Counter()
    for supplier, buyer in Contract.objects.order_by().values_list("supplier_id", "buyer_id").iterator():
        suppliers[supplier] += 1
        if buyer:
            pairs[supplier, buyer] += 1
            buyers[buyer] += 1
    return pairs, suppliers, buyers


def reasons(row, counts, prediction):
    pairs, suppliers, buyers = counts
    s, b = row.supplier_id, row.buyer_id
    n = pairs[s, b]
    result = {}
    if row.lot_bids_count == 1:
        result["single"] = "One bid was recorded for this lot."
    if n >= 3:
        result["repeat"] = f"{n} contracts link this buyer and supplier across the sample."
    if n >= 5 and n >= buyers[b] * .5:
        result["share"] = f"This supplier received {n} of the buyer's {buyers[b]} recorded awards."
    if n >= 5 and n >= suppliers[s] * .8:
        result["dependence"] = f"This buyer accounts for {n} of the supplier's {suppliers[s]} recorded wins."
    if prediction and prediction.predicted_label:
        result["model"] = f"Score {prediction.risk_score:.3f} meets the {prediction.threshold:.3f} cutoff."
    return result


def filtered(request):
    rows = Contract.objects.select_related("supplier", "buyer").defer("screens", "cartel_id", "is_cartel")
    q = request.GET.get("q", "").strip()
    if q:
        rows = rows.filter(Q(tender_id__icontains=q) | Q(supplier__bidder_id__icontains=q)
                           | Q(buyer__buyer_id__icontains=q))
    for param, key in (("year", "tender_year"), ("buyer", "buyer_id"), ("supplier", "supplier_id")):
        value = request.GET.get(param)
        if value:
            if not value.isdecimal() or len(value) > 12:
                return rows.none()
            rows = rows.filter(**{key: int(value)})
    for param, key in (("country", "country"), ("sector", "cpv2")):
        if request.GET.get(param):
            rows = rows.filter(**{key: request.GET[param]})
    return rows


def options(request):
    query = request.GET.copy()
    query.pop("page", None)
    return dict(query=query.urlencode(), years=Contract.objects.order_by("-tender_year")
                .values_list("tender_year", flat=True).distinct())


@page(*REVIEW_ROLES)
@require_POST
def watch(request, kind, pk):
    if kind not in ("supplier", "buyer"):
        return HttpResponseBadRequest("Unknown watch type")
    entity = get_object_or_404(Supplier if kind == "supplier" else Buyer, pk=pk)
    key = dict(user=request.user, kind=kind, reference=str(entity))
    if request.POST.get("action") == "add":
        Watch.objects.get_or_create(**key)
    elif request.POST.get("action") == "remove":
        Watch.objects.filter(**key).delete()
    else:
        return HttpResponseBadRequest("Unknown action")
    return redirect(f"/{kind}s/{pk}/")


@page(*REVIEW_ROLES)
def alerts(request):
    watches = Watch.objects.filter(user=request.user).order_by("kind", "reference")
    rows = filtered(request)
    if request.GET.get("watched"):
        rows = rows.filter(Q(supplier__bidder_id__in=watches.filter(kind="supplier").values("reference")) |
                           Q(buyer__buyer_id__in=watches.filter(kind="buyer").values("reference")))
    counts = screening()
    version = active_model_version()
    predictions = {p.contract_id: p for p in Prediction.objects.filter(model_version=version)
                   .only("contract_id", "predicted_label", "threshold", "risk_score").order_by()}
    rule = request.GET.get("rule")
    items = []
    for row in rows.iterator():
        pred = predictions.get(row.pk)
        flags = reasons(row, counts, pred)
        if flags and (not rule or rule in flags):
            items.append((row, pred, [RULES[k] for k in flags]))
    items.sort(key=lambda item: (-len(item[2]), -item[1].risk_score if item[1] else 1, item[0].pk))
    results = Paginator(items, 25).get_page(request.GET.get("page"))
    return render(request, "dashboard/alerts.html", context(request, "alerts", results=results,
                  watches=watches, rules=RULES, **options(request)))


def shortest_path(root, target, rows):
    """Return one award per relationship in the shortest supplier/buyer chain."""
    if root == target:
        return []
    links = defaultdict(dict)
    for pk, supplier, buyer in rows.exclude(buyer=None).order_by("-tender_year", "id").values_list(
            "pk", "supplier_id", "buyer_id"):
        links["s", supplier].setdefault(("b", buyer), pk)
        links["b", buyer].setdefault(("s", supplier), pk)
    start = ("s", root)
    queue, parent = deque([start]), {start: None}
    while queue:
        current = queue.popleft()
        for other, pk in links[current].items():
            if other in parent:
                continue
            parent[other] = (current, pk)
            if other == ("s", target):
                path = []
                while other != start:
                    other, award = parent[other]
                    path.append(award)
                return path[::-1]
            queue.append(other)
    return []


def relationships(rows, focus, flags, clusters, case):
    nodes, edges = {}, {}

    def node(kind, pk, label, url=""):
        key = f"{kind}:{pk}"
        nodes[key] = dict(id=key, kind=kind, label=str(label), url=url)
        return key

    def link(a, label, b):
        edges[a, b] = {"from": a, "to": b, "label": label}

    for row in rows:
        award = node("Contract", row.pk, f"#{row.pk} · {row.tender_year}", f"/knowledge/{row.pk}/")
        supplier = node("Supplier", row.supplier_id, row.supplier, f"/suppliers/{row.supplier_id}/")
        link(supplier, "won", award)
        if row.buyer_id:
            link(node("Buyer", row.buyer_id, row.buyer, f"/buyers/{row.buyer_id}/"), "awarded", award)
        if row.pk != focus.pk:
            continue
        link(award, "recorded in", node("Country", row.country, row.country))
        if row.cpv2:
            link(award, "sector", node("Sector", row.cpv2, "CPV " + row.cpv2))
        for code in flags:
            link(award, "triggered", node("Indicator", code, RULES[code]))
        for c in clusters:
            link(supplier, "member", node("Community", c.pk, f"#{c.pk} · {c.year_from}–{c.year_to}",
                                          f"/clusters/{c.pk}/"))
        if case:
            link(award, "review", node("Case", case.pk, f"#{case.pk} · {case.status}", f"/cases/{case.pk}/"))
    return {"nodes": list(nodes.values()), "edges": list(edges.values())}


def evidence(row):
    pred = Prediction.objects.filter(contract=row, model_version=active_model_version()).first()
    flags = reasons(row, screening(), pred)
    clusters = list(Cluster.objects.filter(members__supplier=row.supplier, year_from__lte=row.tender_year,
                                           year_to__gte=row.tender_year))
    return pred, flags, clusters


@page(*REVIEW_ROLES)
def explore(request, pk=None):
    if pk is None:
        rows = annotate_contracts(filtered(request), active_model_version()).order_by(
            F("risk_score").desc(nulls_last=True), "id")
        results = Paginator(rows, 20).get_page(request.GET.get("page"))
        if not results.object_list:
            return render(request, "dashboard/knowledge.html", context(request, "knowledge", results=results,
                          **options(request)))
        row = results.object_list[0]
    else:
        results = None
        row = get_object_or_404(Contract.objects.select_related("supplier", "buyer"), pk=pk)
    pred, flags, clusters = evidence(row)
    case = row.cases.first()
    neighborhood = Contract.objects.select_related("supplier", "buyer")
    if request.GET.get("period") == "year":
        neighborhood = neighborhood.filter(tender_year=row.tender_year)
    target = request.GET.get("target", "").strip()
    message = ""
    if target:
        endpoint = Supplier.objects.filter(bidder_id=target).first()
        path = shortest_path(row.supplier_id, endpoint.pk, neighborhood) if endpoint else []
        message = (f"Shortest chain uses {len(path)} awards. The selected contract stays visible."
                   if path else "No link found. Enter a different supplier’s exact ID or widen the period.")
        indexed = neighborhood.in_bulk(path)
        related = [indexed[i] for i in path if i != row.pk]
    else:
        same = neighborhood.exclude(pk=row.pk)
        related = list(same.filter(supplier=row.supplier).order_by("-tender_year", "id")[:4])
        if row.buyer_id:
            related += list(same.filter(buyer=row.buyer).exclude(supplier=row.supplier)
                            .order_by("-tender_year", "id")[:4])
    graph = relationships([row, *related], row, flags, clusters, case)
    return render(request, "dashboard/knowledge.html", context(request, "knowledge", row=row, flags=flags,
                  pred=pred, case=case, clusters=clusters, graph=graph, related=related, results=results,
                  message=message, **options(request)))


@page(*REVIEW_ROLES)
@require_POST
@transaction.atomic
def review(request, pk):
    row = get_object_or_404(Contract.objects.select_for_update(), pk=pk)
    case = row.cases.first()
    if case is None:
        pred, flags, clusters = evidence(row)
        if not pred or not pred.model_version.endswith("-oof"):
            return HttpResponseBadRequest("Run out-of-fold scoring first.")
        case = FlaggedCase.objects.create(contract=row, source="model", score=pred.risk_score,
                                          assignee=request.user)
        case.events.create(author=request.user.get_username(),
                           message=f"Opened manually from {pred.model_version}. " + " ".join(flags.values()))
    return redirect("case_detail", pk=case.pk)


@page(*REVIEW_ROLES)
def report(request, pk):
    case = get_object_or_404(FlaggedCase, pk=pk)
    return case_pdf(case, evidence(case.contract) if case.contract_id else None)
