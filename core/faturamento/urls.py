# core/faturamento/urls.py
from django.urls import path
from . import views

app_name = "faturamento"

urlpatterns = [
    path("", views.painel, name="painel"),
    path("<int:prontuario_id>/confirmar/", views.confirmar_volume, name="confirmar"),
]
