# core/admin.py
from datetime import timedelta
import csv

from django.contrib import admin
from django.http import HttpResponse
from django.utils import timezone

from .models import (
    Setor,
    UsuarioSetor,
    Prontuario,
    Movimentacao,
    LogAuditoria,
    LoteMovimentacao,
    FaturamentoVolume,
    SinalizacaoFaturamento,
)

# =========================
#   Setor / UsuárioSetor
# =========================

@admin.register(Setor)
class SetorAdmin(admin.ModelAdmin):
    list_display = ("nome", "descricao")
    search_fields = ("nome",)


@admin.register(UsuarioSetor)
class UsuarioSetorAdmin(admin.ModelAdmin):
    list_display = ("usuario", "setor", "nivel_acesso")
    search_fields = ("usuario__username", "setor__nome")
    list_filter = ("nivel_acesso",)
    autocomplete_fields = ("usuario", "setor")


# =========================
#   Faturamento (inline no Prontuário)
# =========================

class FaturamentoVolumeInline(admin.TabularInline):
    model = FaturamentoVolume
    extra = 0
    fields = ("numero", "status", "base_posse", "dias_em_posse", "confirmado_em", "confirmado_por")
    readonly_fields = ("confirmado_em", "confirmado_por")
    ordering = ("-numero",)


# =========================
#   Prontuário
# =========================

@admin.register(Prontuario)
class ProntuarioAdmin(admin.ModelAdmin):
    list_display = ("numero", "paciente_nome", "setor_atual", "status", "em_posse_desde", "ultimo_volume")
    search_fields = ("numero", "paciente_nome")
    list_filter = ("status", "setor_atual")
    autocomplete_fields = ("setor_atual",)
    readonly_fields = ("numero",)
    inlines = [FaturamentoVolumeInline]

    # AÇÕES EM MASSA — simulação sem shell
    actions = [
        "simular_posse_1h",
        "simular_posse_6d",
        "simular_posse_31d",
        "simular_posse_65d",
        "zerar_ultimo_volume",
    ]

    def _set_posse(self, request, queryset, *, delta: timedelta):
        """
        Ajusta em_posse_desde para 'agora - delta' e garante status='ocupado'
        (útil para acionar a lógica de volumes/atraso/faturamento).
        """
        ts = timezone.now() - delta
        updated = queryset.update(em_posse_desde=ts, status="ocupado")
        self.message_user(
            request,
            f"{updated} prontuário(s) ajustado(s): status 'ocupado' e posse desde {delta} atrás."
        )

    def simular_posse_1h(self, request, queryset):
        self._set_posse(request, queryset, delta=timedelta(hours=1))
    simular_posse_1h.short_description = "Simular posse há 1 hora (teste rápido)"

    def simular_posse_6d(self, request, queryset):
        self._set_posse(request, queryset, delta=timedelta(days=6))
    simular_posse_6d.short_description = "Simular posse há 6 dias (não internado >5d)"

    def simular_posse_31d(self, request, queryset):
        self._set_posse(request, queryset, delta=timedelta(days=31))
    simular_posse_31d.short_description = "Simular posse há 31 dias (internado ≥30d)"

    def simular_posse_65d(self, request, queryset):
        self._set_posse(request, queryset, delta=timedelta(days=65))
    simular_posse_65d.short_description = "Simular posse há 65 dias (≈2 volumes)"

    def zerar_ultimo_volume(self, request, queryset):
        updated = queryset.update(ultimo_volume=0)
        self.message_user(request, f"{updated} prontuário(s) com último volume zerado.")


# =========================
#   Movimentação
# =========================

@admin.register(Movimentacao)
class MovimentacaoAdmin(admin.ModelAdmin):
    list_display = (
        "prontuario", "tipo", "status", "internado",
        "data_hora", "data_hora_finalizacao",
        "setor_origem", "setor_destino", "usuario_solicitante",
    )
    search_fields = ("prontuario__numero", "prontuario__paciente_nome")
    list_filter = ("tipo", "status", "internado", "data_hora", "data_hora_finalizacao")
    autocomplete_fields = ("prontuario", "usuario_solicitante", "setor_origem", "setor_destino")
    date_hierarchy = "data_hora"
    ordering = ("-data_hora",)

    actions = [
        # Internação
        "marcar_internado",
        "desmarcar_internado",
        # Simular 'dias_em_posse' pela data de criação da mov
        "retroceder_1h",
        "retroceder_6d",
        "retroceder_31d",
        "retroceder_65d",
        "voltar_para_agora",
        # *** PRINCIPAL: colocar o prontuário como 'ocupado' a partir da entrega ***
        "ocupar_prontuario_1h_desde_entrega",
        "ocupar_prontuario_31d_desde_entrega",
        "ocupar_prontuario_65d_desde_entrega",
    ]

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("prontuario", "setor_origem", "setor_destino", "usuario_solicitante")
        )

    # — Internação —
    def marcar_internado(self, request, queryset):
        updated = queryset.update(internado=True)
        self.message_user(request, f"{updated} movimentação(ões) marcada(s) como internado.")
    marcar_internado.short_description = "Marcar como internado"

    def desmarcar_internado(self, request, queryset):
        updated = queryset.update(internado=False)
        self.message_user(request, f"{updated} movimentação(ões) desmarcada(s) como internado.")
    desmarcar_internado.short_description = "Desmarcar internado"

    # — Ajustar timestamps para teste de atraso (age apenas em data_hora) —
    def _shift_data_hora(self, request, queryset, *, delta: timedelta):
        """
        Retrocede data_hora (criação) para simular 'dias_em_posse' nas telas
        que ainda olham para a movimentação. Não mexe na finalização.
        """
        ts = timezone.now() - delta
        updated = queryset.update(data_hora=ts)
        self.message_user(
            request,
            f"{updated} movimentação(ões) tiveram a data/hora retrocedida em {delta}."
        )

    def retroceder_1h(self, request, queryset):
        self._shift_data_hora(request, queryset, delta=timedelta(hours=1))
    retroceder_1h.short_description = "Retroceder data/hora em 1 hora (teste rápido)"

    def retroceder_6d(self, request, queryset):
        self._shift_data_hora(request, queryset, delta=timedelta(days=6))
    retroceder_6d.short_description = "Retroceder data/hora em 6 dias"

    def retroceder_31d(self, request, queryset):
        self._shift_data_hora(request, queryset, delta=timedelta(days=31))
    retroceder_31d.short_description = "Retroceder data/hora em 31 dias"

    def retroceder_65d(self, request, queryset):
        self._shift_data_hora(request, queryset, delta=timedelta(days=65))
    retroceder_65d.short_description = "Retroceder data/hora em 65 dias"

    def voltar_para_agora(self, request, queryset):
        updated = queryset.update(data_hora=timezone.now())
        self.message_user(request, f"{updated} movimentação(ões) ajustadas para agora.")
    voltar_para_agora.short_description = "Ajustar data/hora para agora"

    # — Marcar o PRONTUÁRIO como 'ocupado' a partir de uma ENTREGA —
    def _ocupar_desde_entrega(self, request, queryset, delta: timedelta):
        """
        Para cada movimentação de ENTREGA selecionada:
        - usa a data de finalização (ou criação, se ainda sem finalização) como base;
        - marca o Prontuário como 'ocupado';
        - define em_posse_desde = base - delta.
        Isso dispara a lógica de faturamento/volumes nas telas.
        """
        ok = 0
        for m in queryset.select_related("prontuario"):
            if m.tipo != "entrega":
                continue
            p = m.prontuario
            base = m.data_hora_finalizacao or m.data_hora
            if not base:
                # segurança: se não houver nenhuma das duas, ignora
                continue
            p.status = "ocupado"
            p.em_posse_desde = base - delta
            p.save(update_fields=["status", "em_posse_desde"])
            ok += 1
        self.message_user(
            request,
            f"{ok} prontuário(s) marcados como 'ocupado' com posse retrocedida {delta}."
        )

    def ocupar_prontuario_1h_desde_entrega(self, request, queryset):
        self._ocupar_desde_entrega(request, queryset, timedelta(hours=1))
    ocupar_prontuario_1h_desde_entrega.short_description = "Marcar prontuário 'ocupado' desde 1 hora (pela ENTREGA)"

    def ocupar_prontuario_31d_desde_entrega(self, request, queryset):
        self._ocupar_desde_entrega(request, queryset, timedelta(days=31))
    ocupar_prontuario_31d_desde_entrega.short_description = "Marcar prontuário 'ocupado' desde 31 dias (pela ENTREGA)"

    def ocupar_prontuario_65d_desde_entrega(self, request, queryset):
        self._ocupar_desde_entrega(request, queryset, timedelta(days=65))
    ocupar_prontuario_65d_desde_entrega.short_description = "Marcar prontuário 'ocupado' desde 65 dias (pela ENTREGA)"


# =========================
#   Lote de Movimentação
# =========================

class MovimentacoesInline(admin.TabularInline):
    model = Movimentacao
    fields = ("prontuario", "tipo", "status", "internado", "setor_origem", "setor_destino", "data_hora")
    readonly_fields = ("prontuario", "tipo", "status", "internado", "setor_origem", "setor_destino", "data_hora")
    extra = 0
    can_delete = False
    show_change_link = True
    ordering = ("-data_hora",)


@admin.register(LoteMovimentacao)
class LoteMovimentacaoAdmin(admin.ModelAdmin):
    list_display = (
        "numero_lote", "tipo", "status", "criado_em", "criado_por",
        "total_itens", "concluidos", "pendentes", "tem_observacoes"
    )
    list_filter = ("tipo", "status", "criado_em")
    search_fields = ("numero_lote", "criado_por__username")
    ordering = ("-criado_em",)
    inlines = [MovimentacoesInline]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("criado_por")


# =========================
#   Faturamento
# =========================

@admin.register(FaturamentoVolume)
class FaturamentoVolumeAdmin(admin.ModelAdmin):
    list_display = ("prontuario", "numero", "status", "base_posse", "dias_em_posse", "confirmado_em", "confirmado_por")
    list_filter = ("status", "numero")
    search_fields = ("prontuario__numero", "prontuario__paciente_nome")
    autocomplete_fields = ("prontuario", "confirmado_por")
    ordering = ("-confirmado_em", "-numero")


@admin.register(SinalizacaoFaturamento)
class SinalizacaoFaturamentoAdmin(admin.ModelAdmin):
    list_display = ("movimentacao", "criado_em", "criado_por")
    search_fields = ("movimentacao__prontuario__numero", "movimentacao__prontuario__paciente_nome")
    autocomplete_fields = ("movimentacao", "criado_por")
    readonly_fields = ("criado_em",)
    list_select_related = ("movimentacao", "criado_por")


# =========================
#   Auditoria
# =========================

@admin.register(LogAuditoria)
class LogAuditoriaAdmin(admin.ModelAdmin):
    list_display = ("usuario", "acao", "data_hora")
    search_fields = ("usuario__username", "acao")
    list_filter = ("data_hora",)
    readonly_fields = ("usuario", "acao", "data_hora")
    ordering = ("-data_hora",)
    actions = ["exportar_csv"]

    def exportar_csv(self, request, queryset):
        response = HttpResponse(content_type="text/csv; charset=utf-8-sig")
        response["Content-Disposition"] = 'attachment; filename="log_auditoria.csv"'
        writer = csv.writer(response, quoting=csv.QUOTE_ALL)
        writer.writerow(["Usuário", "Ação", "Data/Hora"])
        for log in queryset:
            writer.writerow([
                getattr(log.usuario, "username", "Sistema"),
                log.acao,
                log.data_hora.strftime("%d/%m/%Y %H:%M"),
            ])
        return response
    exportar_csv.short_description = "Exportar registros selecionados em CSV"
