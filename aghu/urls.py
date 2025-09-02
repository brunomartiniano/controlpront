# aghu/urls.py
from django.urls import path
from django.views.generic import RedirectView
from . import views

app_name = "aghu"

urlpatterns = [
    # /aghu/ -> redireciona para /aghu/pacientes/
    path(
        "",
        RedirectView.as_view(pattern_name="aghu:lista_pacientes", permanent=False),
        name="home",
    ),

    path("pacientes/", views.lista_pacientes, name="lista_pacientes"),
    path("pacientes/<int:prontuario>/", views.detalhes_paciente, name="detalhes_paciente"),

    # rota legado com NOME DIFERENTE para evitar colisão
    path("paciente/<int:prontuario>/", views.detalhes_paciente, name="detalhes_paciente_legacy"),
]
