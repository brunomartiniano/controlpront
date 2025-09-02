# core/pendencias/urls.py
from django.urls import path
from . import views

app_name = "pendencias"

urlpatterns = [
    path("", views.painel, name="painel"),
    path("mov/<int:mov_id>/nao-entregue/", views.marcar_nao_entregue, name="marcar_nao_entregue"),
    path("mov/<int:mov_id>/nao-devolvido/", views.marcar_nao_devolvido, name="marcar_nao_devolvido"),
    path("mov/<int:mov_id>/reprogramar-entrega/", views.reprogramar_entrega, name="reprogramar_entrega"),
    path("mov/<int:mov_id>/reprogramar-devolucao/", views.reprogramar_devolucao, name="reprogramar_devolucao"),
]
