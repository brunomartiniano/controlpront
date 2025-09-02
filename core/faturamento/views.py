from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models.functions import Coalesce
from django.db.models import Exists, OuterRef
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.models import Prontuario, Movimentacao, FaturamentoVolume, SinalizacaoFaturamento
from core.utils import volumes_calculados, volumes_pendentes, get_base_posse

@login_required
def painel(request):
    """
    Lista prontuários com volumes pendentes para faturamento,
    trazendo também informações do lote (última ENTREGA) e do último faturamento.
    """
    now = timezone.now()
    pronts = Prontuario.objects.filter(status="ocupado").select_related("setor_atual")

    pendentes = []
    for p in pronts:
        faltam = volumes_pendentes(p, ref_dt=now)
        if faltam <= 0:
            continue

        # cálculo atual e base de posse (carimbo)
        calc = volumes_calculados(p, ref_dt=now)
        base = get_base_posse(p) or now
        dias = (now - base).days if base else 0

        # última entrega (para mostrar LOTE)
        mov_entrega = (
            Movimentacao.objects
            .filter(prontuario=p, tipo="entrega")
            .select_related("lote")
            .order_by("-data_hora_finalizacao", "-data_hora")
            .first()
        )
        lote = getattr(mov_entrega, "lote", None)

        # último faturamento confirmado
        last_fv = (
            FaturamentoVolume.objects
            .filter(prontuario=p, status="confirmado")
            .order_by("-numero", "-confirmado_em")
            .first()
        )

        # range que será faturado (ex.: V01–V02)
        ultimo_atual = p.ultimo_volume or 0
        faixa_destino = f"V{(ultimo_atual + 1):02d}–V{calc:02d}" if calc > ultimo_atual else "-"

        pendentes.append({
            "prontuario": p,
            "base_posse": base,
            "dias": dias,

            "calc": calc,
            "faltam": faltam,
            "ultimo_volume": ultimo_atual,
            "faixa_destino": faixa_destino,

            # Lote (se houver)
            "lote_id": getattr(lote, "id", None),
            "lote_numero": getattr(lote, "numero_lote", "—"),
            "lote_status": getattr(lote, "get_status_display", lambda: "—")(),
            "lote_tipo": getattr(lote, "get_tipo_display", lambda: "—")(),
            "lote_criado_em": getattr(lote, "criado_em", None),

            # Último faturamento confirmado (se houver)
            "last_fat_num": getattr(last_fv, "numero", None),
            "last_fat_em": getattr(last_fv, "confirmado_em", None),
        })

    # ordem: mais pendentes e há mais tempo
    pendentes.sort(key=lambda x: (-x["faltam"], -x["dias"]))
    return render(request, "core/faturamento/painel.html", {"pendentes": pendentes})


@login_required
@require_POST
def confirmar_volume(request, prontuario_id):
    """
    Confirma TODOS os volumes pendentes do prontuário.
    Após confirmar, remove as sinalizações desse prontuário p/ sumir da tela.
    """
    p = get_object_or_404(Prontuario, pk=prontuario_id)
    now = timezone.now()

    calc = p.volumes_calculados(ref_dt=now)
    atual = p.ultimo_volume or 0
    if calc <= atual:
        messages.info(request, "Nenhum volume pendente para este prontuário.")
        return redirect("faturamento:painel")

    base = p.em_posse_desde
    if not base:
        # fallback: última entrega concluída
        m = (p.movimentacoes
               .filter(tipo="entrega")
               .order_by("-data_hora_finalizacao", "-data_hora")
               .first())
        base = (m.data_hora_finalizacao or m.data_hora) if m else now

    # registra histórico volume a volume (idempotente)
    for numero in range(atual + 1, calc + 1):
        fv, _ = FaturamentoVolume.objects.get_or_create(
            prontuario=p, numero=numero,
            defaults={
                "base_posse": base,
                "dias_em_posse": (now - base).days,
                "status": "confirmado",
                "confirmado_em": now,
                "confirmado_por": request.user,
            }
        )
        # Se já existia, garante confirmado
        if fv.status != "confirmado":
            fv.status = "confirmado"
            fv.confirmado_em = now
            fv.confirmado_por = request.user
            fv.save(update_fields=["status", "confirmado_em", "confirmado_por"])

    p.ultimo_volume = calc
    p.save(update_fields=["ultimo_volume"])

    # Limpa sinalizações do prontuário (para ele sumir desta tela)
    SinalizacaoFaturamento.objects.filter(movimentacao__prontuario=p).delete()

    messages.success(
        request,
        f"Volume(s) até {calc:02d} confirmado(s) para o prontuário {p.numero}."
    )
    return redirect("faturamento:painel")
