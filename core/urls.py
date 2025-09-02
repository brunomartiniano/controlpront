from django.urls import path, include
from . import views
from .views import buscar_paciente, consultar_paciente_ajax

app_name = "core"

urlpatterns = [
    # Painéis
    path("", views.dashboard, name="dashboard"),
    path("painel-logistica/", views.painel_logistica, name="painel_logistica"),

    # Listagens
    path("movimentacoes/", views.movimentacoes, name="movimentacoes"),
    path("movimentacoes-lote/", views.movimentacoes, name="movimentacoes_lote"),

    path("lotes/", views.lista_lotes, name="lista_lotes"),
    path("lotes/<int:pk>/", views.detalhe_lote, name="detalhe_lote"),

    # Solicitação (SAME -> Setor)
    path("nova-solicitacao/", views.nova_solicitacao, name="nova_solicitacao"),
    path("lotes/solicitacao/novo/", views.criar_lote_solicitacao, name="criar_lote_solicitacao"),
    path("lotes/<int:pk>/encaminhar/", views.encaminhar_lote, name="encaminhar_lote"),

    # Entrega (Logística -> Setor)
    path("lotes/entrega/novo/", views.criar_lote_entrega, name="criar_lote_entrega"),
    path("lotes/<int:pk>/confirmar-entrega/", views.confirmar_entrega_lote, name="confirmar_entrega_lote"),
    path("lotes/<int:pk>/confirmar-recebimento/", views.confirmar_recebimento_lote, name="confirmar_recebimento_lote"),

    # Devolução (Setor -> SAME)
    path("lotes/devolucao/novo/", views.criar_lote_devolucao, name="criar_lote_devolucao"),
    path("lotes/<int:pk>/encaminhar-devolucao/", views.encaminhar_lote_devolucao, name="encaminhar_lote_devolucao"),
    path("lotes/<int:pk>/confirmar-devolucao/", views.confirmar_devolucao_lote, name="confirmar_devolucao_lote"),
    path("lotes/<int:pk>/finalizar-devolucao/", views.finalizar_devolucao_lote, name="finalizar_devolucao_lote"),

    # Logística (ações adicionais)
    path("logistica/coletar-lote/<int:pk>/", views.coletar_lote_logistica, name="coletar_lote_logistica"),
    path("logistica/entregar-lote/<int:pk>/", views.entregar_lote_logistica, name="entregar_lote_logistica"),

    # >>> Ajustes para prontuários alfanuméricos (TST0004 etc.)
    path("prontuario/<str:numero>/", views.detalhe_prontuario, name="detalhe_prontuario"),
    path("paciente/<str:prontuario>/", views.detalhes_paciente, name="detalhes_paciente"),
    path("historico-prontuario/<str:prontuario_numero>/", views.historico_prontuario, name="historico_prontuario"),

    # Auditoria
    path("auditoria/", views.auditoria_logs, name="auditoria_logs"),
    path("auditoria/exportar-pdf/", views.exportar_auditoria_pdf, name="exportar_auditoria_pdf"),
    path("auditoria/exportar-csv/", views.exportar_auditoria_csv, name="exportar_auditoria_csv"),

    # AJAX
    path("buscar-paciente/", buscar_paciente, name="buscar_paciente"),
    path("consultar-paciente/", consultar_paciente_ajax, name="consultar_paciente_ajax"),

    # AGHU (link da barra já aponta para /aghu/)
    path("aghu/", include("aghu.urls")),

    # Minhas movimentações
    path("minhas-movimentacoes/", views.minhas_movimentacoes, name="minhas_movimentacoes"),

    # Entrega/Recebimento parciais
    path("logistica/entregar-prontuarios/<int:lote_id>/", views.confirmar_entrega_parcial, name="confirmar_entrega_parcial"),
    path("lotes/<int:lote_id>/confirmar-recebimento-parcial/", views.confirmar_recebimento_parcial, name="confirmar_recebimento_parcial"),

    # Observação
    path("mov/<int:pk>/obs/", views.atualizar_obs_mov, name="atualizar_obs_mov"),
    
    # Sinalizar para faturamento (controle interno SAME)
    path("lotes/<int:lote_id>/sinalizar-faturamento/", views.sinalizar_faturamento_lote, name="sinalizar_faturamento_lote",),

]
