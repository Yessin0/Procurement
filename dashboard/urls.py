from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("cases/", views.cases, name="cases"),
    path("cases/<int:pk>/", views.case_detail, name="case_detail"),
    path("model/", views.model_page, name="model"),
    path("graph/", views.graph_page, name="graph"),
    path("clusters/<int:pk>/", views.cluster_detail, name="cluster_detail"),
    path("login/", auth_views.LoginView.as_view(template_name="dashboard/login.html", redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("data/", views.data_page, name="data"),
]