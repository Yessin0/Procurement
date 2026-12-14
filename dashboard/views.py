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
    return {"role": role, "page": name, "can_review": role in REVIEW_ROLES, **extra}


@page(*ALL_ROLES)
def home(request):
    return render(request, "dashboard/home.html", context(request, "home"))


@page(*REVIEW_ROLES)
def cases(request):
    return render(request, "dashboard/cases.html", context(request, "cases"))


@page(*REVIEW_ROLES)
def case_detail(request, pk):
    case = get_object_or_404(FlaggedCase, pk=pk)
    return render(request, "dashboard/case_detail.html", context(request, "cases", case=case))


@page(*ALL_ROLES)
def model_page(request):
    return render(request, "dashboard/model.html", context(request, "model"))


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