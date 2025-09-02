# controlpront/urls.py
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path('admin/', admin.site.urls),

    # Núcleo
    path('', include('core.urls')),

    # Módulos com namespace
    path('faturamento/', include(('core.faturamento.urls', 'faturamento'), namespace='faturamento')),
    path('pendencias/', include(('core.pendencias.urls', 'pendencias'), namespace='pendencias')),

    # AGHU (namespacado)
    path('aghu/', include(('aghu.urls', 'aghu'), namespace='aghu')),

    # Autenticação
    path('authentication/', include('authentication.urls')),
]
