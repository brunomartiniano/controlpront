# core/pendencias/views.py
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from core.decorators import usuario_interno_required
from core.models import LoteMovimentacao, Movimentacao


# -----------------------
# Utilitários internos
# -----------------------

def _voltar(request, fallback="pendencias:painel"):
    """
    Redireciona para:
    - ?next=... (POST/GET) se permitido
    - HTTP_REFERER se permitido
    - rota fallback
    """
    next_url = request.POST.get("next") or request.GET.get("next")
    if next_url and url_has_allowed_host_and_scheme(next_url, {request.get_host()}):
        return redirect(next_url)

    ref = request.META.get("HTTP_REFERER")
    if ref and url_has_allowed_host_and_scheme(ref, {request.get_host()}):
        return redirect(ref)

    return redirect(fallback)


def _anexa_obs(mov: Movimentacao, usuario, texto: str):
    """Tenta anexar observação com carimbo; faz fallback simples se o método não existir."""
    texto = (texto or "").strip()
    if not texto:
        return
    try:
        mov.anexar_observacao(usuario, texto)
    except Exception:
        anterior = (mov.observacoes or "").strip()
        mov.observacoes = (anterior + "\n" if anterior else "") + texto


# -----------------------
# Painel
# -----------------------

@login_required
@usuario_interno_required(niveis_permitidos=["logistica", "same", "admin"])
def painel(request):
    """
    Mostra pendências: movimentações SEM lote e status='pendente'
    dos tipos ENTREGA e DEVOLUÇÃO, com filtros.
    """
    tipo = (request.GET.get("tipo") or "").lower().strip()
    q = (request.GET.get("q") or "").strip()

    base = (
        Movimentacao.objects
        .select_related("prontuario", "setor_origem", "setor_destino")
        .filter(lote__isnull=True, status="pendente", tipo__in=["entrega", "devolucao"])
        .order_by("-data_hora")
    )

    # contadores por tipo (antes de aplicar o filtro 'tipo')
    total_entregas = base.filter(tipo="entrega").count()
    total_devolucoes = base.filter(tipo="devolucao").count()
    total_geral = total_entregas + total_devolucoes

    qs = base
    if tipo in ("entrega", "devolucao"):
        qs = qs.filter(tipo=tipo)

    if q:
        # busca em prontuário (nº exato ou contains) e em nome do paciente
        qs = qs.filter(
            Q(prontuario__numero__icontains=q) |
            Q(prontuario__paciente_nome__icontains=q)
        )

    return render(
        request,
        "core/pendencias/painel.html",
        {
            "pendencias": qs,
            "filtro_tipo": tipo,
            "q": q,
            "total_entregas": total_entregas,
            "total_devolucoes": total_devolucoes,
            "total_geral": total_geral,
        },
    )


# -----------------------
# Ações de marcação
# -----------------------

@login_required
@usuario_interno_required(niveis_permitidos=["logistica", "admin"])
@require_POST
@transaction.atomic
def marcar_nao_entregue(request, mov_id: int):
    mov = get_object_or_404(Movimentacao, pk=mov_id, tipo="entrega")
    if mov.status == "concluida":
        messages.info(request, "Essa entrega já está concluída.")
        return _voltar(request)

    mov.lote = None
    mov.status = "pendente"
    motivo = (request.POST.get("obs") or "").strip()
    _anexa_obs(mov, request.user, f"Marcado como NÃO ENTREGUE. {('Motivo: ' + motivo) if motivo else ''}".strip())
    mov.save(update_fields=["lote", "status", "observacoes"])

    messages.warning(request, f"Entrega do prontuário #{mov.prontuario.numero} marcada como NÃO ENTREGUE.")
    return _voltar(request)


@login_required
@usuario_interno_required(niveis_permitidos=["same", "admin"])
@require_POST
@transaction.atomic
def marcar_nao_devolvido(request, mov_id: int):
    mov = get_object_or_404(Movimentacao, pk=mov_id, tipo="devolucao")
    if mov.status == "concluida":
        messages.info(request, "Essa devolução já está concluída.")
        return _voltar(request)

    mov.lote = None
    mov.status = "pendente"
    motivo = (request.POST.get("obs") or "").strip()
    _anexa_obs(mov, request.user, f"Marcado como NÃO DEVOLVIDO. {('Motivo: ' + motivo) if motivo else ''}".strip())
    mov.save(update_fields=["lote", "status", "observacoes"])

    messages.warning(request, f"Devolução do prontuário #{mov.prontuario.numero} marcada como NÃO DEVOLVIDA.")
    return _voltar(request)


# -----------------------
# Reprogramações (cria novo lote 1-a-1)
# -----------------------

@login_required
@usuario_interno_required(niveis_permitidos=["logistica", "admin"])
@require_POST
@transaction.atomic
def reprogramar_entrega(request, mov_id: int):
    mov = get_object_or_404(Movimentacao, pk=mov_id, tipo="entrega")

    lote = LoteMovimentacao.objects.create(
        tipo="entrega",
        status="pendente",
        criado_por=request.user,
        setor_origem=mov.setor_origem,
        setor_destino=mov.setor_destino,
        observacoes="Lote criado via 'Reprogramar Entrega' (Pendências).",
    )

    mov.lote = lote
    mov.status = "pendente"
    _anexa_obs(mov, request.user, f"Reprogramado para o lote {lote.numero_lote}.")
    mov.save(update_fields=["lote", "status", "observacoes"])

    messages.success(request, f"Entrega reprogramada no lote {lote.numero_lote}.")
    return redirect("core:detalhe_lote", pk=lote.pk)


@login_required
@usuario_interno_required(niveis_permitidos=["same", "admin"])
@require_POST
@transaction.atomic
def reprogramar_devolucao(request, mov_id: int):
    mov = get_object_or_404(Movimentacao, pk=mov_id, tipo="devolucao")

    lote = LoteMovimentacao.objects.create(
        tipo="devolucao",
        status="pendente",
        criado_por=request.user,
        setor_origem=mov.setor_origem,
        setor_destino=mov.setor_destino,
        observacoes="Lote criado via 'Reprogramar Devolução' (Pendências).",
    )

    mov.lote = lote
    mov.status = "pendente"
    _anexa_obs(mov, request.user, f"Reprogramado para o lote {lote.numero_lote}.")
    mov.save(update_fields=["lote", "status", "observacoes"])

    messages.success(request, f"Devolução reprogramada no lote {lote.numero_lote}.")
    return redirect("core:detalhe_lote", pk=lote.pk)
