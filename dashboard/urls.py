from django.contrib.auth import views as auth_views
from django.urls import path

from . import views, intelligence

urlpatterns = [
    path("", views.home, name="home"),
    path("suppliers/", views.directory, {"kind": "supplier"}, name="suppliers"),
    path("buyers/", views.directory, {"kind": "buyer"}, name="buyers"),
    path("buyers/<int:buyer_pk>/", views.contracts, name="buyer"),
    path("alerts/", intelligence.alerts, name="alerts"),
    path("watch/<str:kind>/<int:pk>/", intelligence.watch, name="watch"),
    path("knowledge/", intelligence.explore, name="knowledge"),
    path("knowledge/<int:pk>/", intelligence.explore, name="evidence"),
    path("knowledge/<int:pk>/review/", intelligence.review, name="start_review"),
    path("cases/<int:pk>/report/", intelligence.report, name="case_report"),
    path("contracts/", views.contracts, name="contracts"),
    path("suppliers/<int:pk>/", views.contracts, name="supplier"),
    path("cases/", views.cases, name="cases"),
    path("cases/<int:pk>/", views.case_detail, name="case_detail"),
    path("model/", views.model_page, name="model"),
    path("graph/", views.graph_page, name="graph"),
    path("clusters/<int:pk>/", views.cluster_detail, name="cluster_detail"),
    path("login/", auth_views.LoginView.as_view(template_name="dashboard/login.html", redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("data/", views.data_page, name="data"),
]