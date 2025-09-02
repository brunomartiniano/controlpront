
import csv
import json
from datetime import timedelta
from functools import wraps
from io import BytesIO

# ───────── Django ─────────
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q, Count, Max, Exists, OuterRef, IntegerField, F
from django.db.models.functions import TruncDate
from django.http import (
    HttpResponse, HttpResponseForbidden, JsonResponse
)
from django.shortcuts import (
    render, redirect, get_object_or_404
)
from django.urls import reverse
from django.utils.dateparse import parse_date
from django.utils.timezone import now, localdate
from django.views.decorators.http import require_http_methods

# ───────── ReportLab (PDF) ─────────
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

# ───────── Projeto (AGHU) ─────────
from aghu.connections import AGHUDatabaseConnection
from aghu.queries import PacienteQuery

# ───────── App local ─────────
from core.decorators import usuario_interno_required  # decorator centralizado
from core.models import (
    Movimentacao, Setor, Prontuario,
    UsuarioSetor, LogAuditoria,
)
from core.utilitarios import registrar_log  # logging helper

from datetime import datetime
from random import randint


# core/views.py
from django.shortcuts import get_object_or_404
from django.utils.timezone import now
from django.views.decorators.http import require_POST



from django.http import HttpResponseRedirect



def prontuarios_parados_set():
    """
    Retorna um set() de IDs de prontuários cuja última entrega
    ocorreu há ≥30 dias em destino ≠ SAME e sem movimentação posterior.
    """
    limite = now() - timedelta(days=30)

    entregas = (
        Movimentacao.objects
        .filter(tipo="entrega")
        .values("prontuario_id")
        .annotate(
            ultima=Max("data_hora"),
            destino=Max("setor_destino__nome")
        )
        .filter(ultima__lte=limite)
    )

    ids = set()
    for row in entregas:
        if (row["destino"] or "").upper() == "SAME":
            continue
        posterior = Movimentacao.objects.filter(
            prontuario_id=row["prontuario_id"],
            data_hora__gt=row["ultima"]
        ).exists()
        if not posterior:
            ids.add(row["prontuario_id"])
    return ids





class LoginCustomizadoView(LoginView):
    """Redireciona o usuário para o painel adequado após login."""

    def get_success_url(self):
        try:
            ui = UsuarioSetor.objects.get(usuario=self.request.user)
            if ui.nivel_acesso == "logistica" or ui.setor.nome.lower() == "same":
                return reverse("core:painel_logistica")
        except UsuarioSetor.DoesNotExist:
            pass
        return reverse("core:dashboard")



# from django.shortcuts import render
# from django.utils.timezone import now, timedelta
# from django.db.models import Count, Q, Case, When, Value, BooleanField
# from django.contrib.auth.decorators import login_required
# from core.models import Movimentacao, LoteMovimentacao

# @login_required
# def dashboard(request):
#     hoje = now().date()
    
#     # Últimos 7 dias para gráfico
#     dias = [hoje - timedelta(days=i) for i in range(6, -1, -1)]
#     labels_dias = [d.strftime('%d/%m') for d in dias]
#     dados_dias = [Movimentacao.objects.filter(data_hora__date=d).count() for d in dias]

#     # Total movimentações por tipo para gráfico pizza
#     tipos_qs = (
#         Movimentacao.objects
#         .values('tipo')
#         .annotate(total=Count('id'))
#         .order_by('tipo')
#     )
#     tipo_choices = dict(Movimentacao.TIPO_CHOICES)
#     labels_tipos = [tipo_choices.get(item['tipo'], item['tipo'].capitalize()) for item in tipos_qs]
#     dados_tipos = [item['total'] for item in tipos_qs]

#     # Top 7 usuários solicitantes para gráfico barras
#     top_users_qs = (
#         Movimentacao.objects.values('usuario_solicitante__username')
#         .annotate(total=Count('id'))
#         .order_by('-total')[:7]
#     )
#     labels_users = [item['usuario_solicitante__username'] or 'Desconhecido' for item in top_users_qs]
#     dados_users = [item['total'] for item in top_users_qs]

#     # Define a condição para atraso conforme internado e dias
#     atraso_q = Q(
#         Q(internado=False, data_hora__date__lte=hoje - timedelta(days=5)) |
#         Q(internado=True, data_hora__date__lte=hoje - timedelta(days=31))
#     )
#     # Excluir prontuários arquivados e considerar só movimentações concluídas
#     base_qs = Movimentacao.objects.filter(
#         status='concluida'
#     ).exclude(
#         prontuario__status='arquivo'
#     ).annotate(
#         em_atraso=Case(
#             When(atraso_q, then=Value(True)),
#             default=Value(False),
#             output_field=BooleanField()
#         )
#     )

#     total_atrasos = base_qs.filter(em_atraso=True).count()

#     # Atrasos por setor (setor destino)
#     atrasos_por_setor = (
#         base_qs.filter(em_atraso=True)
#         .values('setor_destino__nome')
#         .annotate(total=Count('id'))
#         .order_by('-total')
#     )

#     # Últimos lotes com movimentações atrasadas
#     lotes_atrasados = (
#         LoteMovimentacao.objects
#         .filter(movimentacoes__in=base_qs.filter(em_atraso=True))
#         .distinct()
#         .order_by('-criado_em')[:5]
#     )

#     context = {
#         'kpi_solic_abertas': Movimentacao.objects.filter(status='pendente', tipo='solicitacao').count(),
#         'kpi_entregas': Movimentacao.objects.filter(status='concluida', tipo='entrega').count(),
#         'kpi_devolucoes': Movimentacao.objects.filter(status='concluida', tipo='devolucao').count(),
#         'kpi_pendentes': Movimentacao.objects.filter(status='pendente').count(),

#         'labels_dias': labels_dias,
#         'dados_dias': dados_dias,
#         'labels_tipos': labels_tipos,
#         'dados_tipos': dados_tipos,
#         'labels_users': labels_users,
#         'dados_users': dados_users,

#         'lotes_recentes': LoteMovimentacao.objects.order_by('-criado_em')[:5],

#         'total_atrasos': total_atrasos,
#         'atrasos_por_setor': atrasos_por_setor,
#         'lotes_atrasados': lotes_atrasados,
#     }

#     return render(request, 'core/dashboard.html', context)



# imports
from django.shortcuts import render
from django.utils.timezone import now
from datetime import timedelta
from collections import Counter
from django.db.models import Count

from django.contrib.auth.decorators import login_required
from core.models import Movimentacao, LoteMovimentacao

@login_required
def dashboard(request):
    hoje = now().date()

    # --- Últimos 7 dias (gráfico de barras) ---
    dias = [hoje - timedelta(days=i) for i in range(6, -1, -1)]
    labels_dias = [d.strftime('%d/%m') for d in dias]
    dados_dias = [Movimentacao.objects.filter(data_hora__date=d).count() for d in dias]

    # --- Movimentações por tipo (pizza) ---
    tipos_qs = (
        Movimentacao.objects
        .values('tipo')
        .annotate(total=Count('id'))
        .order_by('tipo')
    )
    tipo_choices = dict(Movimentacao.TIPO_CHOICES)
    labels_tipos = [tipo_choices.get(item['tipo'], item['tipo'].capitalize()) for item in tipos_qs]
    dados_tipos = [item['total'] for item in tipos_qs]

    # --- Top 7 usuários solicitantes (barras) ---
    top_users_qs = (
        Movimentacao.objects.values('usuario_solicitante__username')
        .annotate(total=Count('id'))
        .order_by('-total')[:7]
    )
    labels_users = [item['usuario_solicitante__username'] or 'Desconhecido' for item in top_users_qs]
    dados_users = [item['total'] for item in top_users_qs]

    # =======================
    #   ATRASOS (correção)
    # =======================
    ATIVOS = ["aberta", "pendente", "em_preparacao", "em_deslocamento"]

    # Candidatas: somente ENTREGAS ativas, excluindo prontuário já no SAME (arquivo)
    movs_ativas = (
        Movimentacao.objects
        .select_related("prontuario", "setor_destino", "lote")
        .filter(tipo="entrega", status__in=ATIVOS)
        .exclude(prontuario__status="arquivo")
    )

    # Usa a MESMA regra do model (property em_atraso) para não divergir
    movs_atrasadas = [m for m in movs_ativas if m.em_atraso]
    total_atrasos = len(movs_atrasadas)

    # Atrasos por setor (nome do setor destino)
    cont_por_setor = Counter(
        (m.setor_destino.nome if m.setor_destino else "—") for m in movs_atrasadas
    )
    atrasos_por_setor = [
        {"setor_destino__nome": nome, "total": total}
        for nome, total in cont_por_setor.most_common()
    ]

    # Últimos lotes com atrasos
    lotes_ids = {m.lote_id for m in movs_atrasadas if m.lote_id}
    lotes_atrasados = (
        LoteMovimentacao.objects
        .filter(id__in=lotes_ids)
        .order_by('-criado_em')[:5]
    )

    context = {
        # KPIs
        "kpi_solic_abertas": Movimentacao.objects.filter(status="pendente", tipo="solicitacao").count(),
        "kpi_entregas": Movimentacao.objects.filter(status="concluida", tipo="entrega").count(),
        "kpi_devolucoes": Movimentacao.objects.filter(status="concluida", tipo="devolucao").count(),
        # Se o card é "Solicitações Pendentes", use este para renderizar
        "kpi_pendentes": Movimentacao.objects.filter(status="pendente", tipo="solicitacao").count(),

        # Gráficos
        "labels_dias": labels_dias,
        "dados_dias": dados_dias,
        "labels_tipos": labels_tipos,
        "dados_tipos": dados_tipos,
        "labels_users": labels_users,
        "dados_users": dados_users,

        # Lotes
        "lotes_recentes": LoteMovimentacao.objects.order_by('-criado_em')[:5],

        # Atrasos
        "total_atrasos": total_atrasos,
        "atrasos_por_setor": atrasos_por_setor,
        "lotes_atrasados": lotes_atrasados,
    }

    return render(request, "core/dashboard.html", context)



def buscar_ou_criar_prontuario(numero: str):
    numero = (numero or "").strip()
    if not numero:
        return None
    try:
        return Prontuario.objects.get(numero=numero)
    except Prontuario.DoesNotExist:
        conn = AGHUDatabaseConnection()
        try:
            res = conn.execute(PacienteQuery.detalhes_por_prontuario(), (int(numero),))
        except ValueError:
            return None
        if res:
            row = res[0]
            nome = (row.get("nome") or "").strip()
            nome_social = (row.get("nome_social") or "").strip()
            paciente_nome = nome_social if nome_social else nome
            return Prontuario.objects.create(numero=numero, paciente_nome=paciente_nome)
    return None




class LoginCustomizadoView(LoginView):
    """Redireciona o usuário para o painel adequado após login."""

    def get_success_url(self):
        try:
            ui = UsuarioSetor.objects.get(usuario=self.request.user)
            if ui.nivel_acesso == "logistica" or ui.setor.nome.lower() == "same":
                return reverse("core:painel_logistica")
        except UsuarioSetor.DoesNotExist:
            pass
        return reverse("core:dashboard")





@login_required
@usuario_interno_required()
@require_http_methods(["POST"])
def encaminhar_devolucao(request, pk):
    devolucao = get_object_or_404(Movimentacao, pk=pk, tipo="devolucao", status="pendente")
    if request.usuario_interno.setor.nome.upper() != "SAME":
        messages.error(request, "Apenas o setor SAME pode encaminhar devoluções.")
        return redirect("core:movimentacoes")

    devolucao.status = "em_deslocamento"
    devolucao.usuario_entregador = request.user
    devolucao.data_hora = now()
    devolucao.save()

    pront = devolucao.prontuario
    pront.status = "em_transito"
    pront.setor_atual = devolucao.setor_destino
    pront.save()

    registrar_log(request, f"Prontuário {pront.numero} em devolução para SAME.")
    messages.success(request, "Devolução encaminhada.")
    return redirect("core:movimentacoes")



@login_required
@usuario_interno_required()
def buscar_paciente(request):
    return render(request, "core/buscar_paciente.html")


@login_required
@usuario_interno_required()
def consultar_paciente_ajax(request):
    numero = request.GET.get("numero", "").strip()
    if not numero.isdigit():
        return JsonResponse({"erro": "Número inválido"})

    conn = AGHUDatabaseConnection()
    res = conn.execute(PacienteQuery.detalhes_por_prontuario(), (int(numero),))
    if not res:
        return JsonResponse({"erro": "Prontuário não encontrado"})

    row = res[0]
    return JsonResponse({
        "nome": row.get("nome", ""),
        "nome_social": row.get("nome_social", "") or "",
        "nascimento": row.get("nascimento", ""),
        "mae": row.get("nome_mae", "")
    })


# ===============================================================
# 8. Histórico do Prontuário
# ===============================================================

@login_required
@usuario_interno_required()
def historico_prontuario(request, prontuario_numero):
    prontuario = get_object_or_404(Prontuario, numero=prontuario_numero)
    historico = Movimentacao.objects.filter(prontuario=prontuario).order_by("-data_hora")
    return render(request, "core/historico_prontuario.html", {
        "prontuario": prontuario,
        "historico": historico
    })
    
    
    
    
@login_required
@usuario_interno_required(niveis_permitidos=["admin"])
def auditoria_logs(request):
    """Lista os registros de auditoria com filtros por usuário, ação, prontuário, lote e datas."""
    q           = request.GET.get("q", "").strip()
    usuario     = request.GET.get("usuario", "").strip()
    prontuario  = request.GET.get("prontuario", "").strip()
    lote        = request.GET.get("lote", "").strip()
    di, df      = request.GET.get("data_inicio", ""), request.GET.get("data_fim", "")

    logs = LogAuditoria.objects.select_related("usuario").order_by("-data_hora")
    if q:
        logs = logs.filter(acao__icontains=q)
    if usuario:
        logs = logs.filter(usuario__username__icontains=usuario)
    if prontuario:
        logs = logs.filter(acao__icontains=prontuario)  # assume que prontuário aparece no texto da ação
    if lote:
        logs = logs.filter(acao__icontains=lote)  # assume que lote também está no texto da ação
    if di and (d := parse_date(di)):
        logs = logs.filter(data_hora__date__gte=d)
    if df and (d := parse_date(df)):
        logs = logs.filter(data_hora__date__lte=d)

    page_obj = Paginator(logs, 20).get_page(request.GET.get("page"))
    return render(request, "core/auditoria.html", {
        "page_obj": page_obj,
        "query": q,
        "usuario": usuario,
        "prontuario": prontuario,
        "lote": lote,
        "data_inicio": di,
        "data_fim": df,
    })

# core/views.py
import csv
from django.http import HttpResponse
from django.contrib.auth.decorators import login_required
from core.decorators import usuario_interno_required
from .models import LogAuditoria
from django.utils.dateparse import parse_date
from django.template.loader import render_to_string
from reportlab.pdfgen import canvas  # ou use outra lib se desejar PDF real

@login_required
@usuario_interno_required(niveis_permitidos=["admin"])
def exportar_auditoria_pdf(request):
    # (simples placeholder para testar)
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="auditoria.pdf"'

    p = canvas.Canvas(response)
    p.drawString(100, 800, "Exportação de Auditoria em PDF ainda não implementada.")
    p.showPage()
    p.save()
    return response


@login_required
@usuario_interno_required(niveis_permitidos=["admin"])
def exportar_auditoria_csv(request):
    q = request.GET.get("q", "").strip()
    usuario = request.GET.get("usuario", "").strip()
    di, df = request.GET.get("data_inicio", ""), request.GET.get("data_fim", "")

    logs = LogAuditoria.objects.select_related("usuario").order_by("-data_hora")
    if q:
        logs = logs.filter(acao__icontains=q)
    if usuario:
        logs = logs.filter(usuario__username__icontains=usuario)
    if di and (d := parse_date(di)):
        logs = logs.filter(data_hora__date__gte=d)
    if df and (d := parse_date(df)):
        logs = logs.filter(data_hora__date__lte=d)

    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="auditoria.csv"'

    writer = csv.writer(response)
    writer.writerow(["Usuário", "Ação", "Data e Hora", "IP", "Descrição"])
    for log in logs:
        writer.writerow([
            log.usuario.username,
            log.acao,
            log.data_hora.strftime("%d/%m/%Y %H:%M"),
            log.ip or "-",
            log.descricao.replace("\n", " ") if log.descricao else "",
        ])
    return response


# ───────── Pacote padrão / terceiros ─────────

def _criar_lote(tipo: str, usuario, observacoes=""):
    """Cria e retorna um LoteMovimentacao no status 'pendente'."""
    return LoteMovimentacao.objects.create(
        tipo=tipo,
        status="pendente",
        criado_por=usuario,
        observacoes=observacoes.strip(),
    )


def _adicionar_mov_ao_lote(lote, prontuario: Prontuario, user, setor_origem, setor_destino, obs=""):
    """Cria uma Movimentacao vinculada a `lote`."""
    return Movimentacao.objects.create(
        lote=lote,
        prontuario=prontuario,
        tipo=lote.tipo,
        status="pendente" if lote.tipo == "devolucao" else "em_preparacao",
        setor_origem=setor_origem,
        setor_destino=setor_destino,
        usuario_solicitante=user,
        observacoes=obs,
    )


@login_required
@usuario_interno_required()
@require_http_methods(["GET", "POST"])
def criar_lote_entrega(request):
    session_key = "lote_entrega_sessao"
    lista = request.session.get(session_key, [])

    # Adiciona prontuário
    if request.method == "POST" and "adicionar" in request.POST:
        numero = request.POST.get("novo_prontuario", "").strip()
        pront = Prontuario.objects.filter(numero=numero).first()

        if not pront:
            messages.warning(request, f"Prontuário {numero} não encontrado.")
        elif pront.status != "arquivo":
            messages.warning(request, f"Prontuário {numero} está indisponível.")
        elif numero in lista:
            messages.info(request, f"Prontuário {numero} já está na lista.")
        else:
            lista.append(numero)
            request.session[session_key] = lista
            request.session.modified = True
        return redirect("core:nova_entrega")

    # Remove prontuário
    if "remover" in request.GET:
        numero = request.GET["remover"]
        if numero in lista:
            lista.remove(numero)
            request.session[session_key] = lista
            request.session.modified = True
        return redirect("core:nova_entrega")

    # Cadastrar lote
    if request.method == "POST" and "cadastrar" in request.POST:
        obs = request.POST.get("observacoes", "").strip()
        setor_destino = request.usuario_interno.setor
        setor_log = Setor.objects.filter(nome__iexact="LOGISTICA").first()

        if not setor_log:
            messages.error(request, "Setor LOGÍSTICA não está cadastrado.")
            return redirect("core:nova_entrega")

        if not lista:
            messages.warning(request, "Nenhum prontuário foi adicionado.")
            return redirect("core:nova_entrega")

        lote = LoteMovimentacao.objects.create(
            tipo="entrega",
            criado_por=request.user,
            observacoes=obs,
            numero=gerar_numero_lote()
        )

        for numero in lista:
            pront = Prontuario.objects.get(numero=numero)
            Movimentacao.objects.create(
                lote=lote,
                tipo="entrega",
                status="em_preparacao",
                prontuario=pront,
                setor_origem=setor_log,
                setor_destino=setor_destino,
                usuario_solicitante=request.user,
                observacoes=obs
            )
        request.session[session_key] = []
        request.session.modified = True
        messages.success(request, f"Lote #{lote.numero} criado com sucesso.")
        return redirect("core:lista_lotes")

    # Exibe página
    prontuarios = Prontuario.objects.filter(numero__in=lista)
    return render(request, "core/nova_entrega.html", {
        "prontuarios": prontuarios,
        "lista": lista
    })




@login_required
@usuario_interno_required()
@require_http_methods(["GET", "POST"])
def criar_lote_devolucao(request):
    """
    Setor ocupante devolve vários prontuários ao SAME em um único lote.
    Somente prontuários com status 'ocupado' e pertencentes ao setor atual podem ser incluídos.
    """
    key       = "lote_devolucao_prontuarios"
    lista     = request.session.get(key, [])
    ui_setor  = request.usuario_interno.setor        # setor atual (origem da devolução)

    # ── 1. Adicionar prontuário ─────────────────────────────────────
    if request.method == "POST" and "adicionar" in request.POST:
        num   = request.POST.get("novo_prontuario", "").strip()
        pront = Prontuario.objects.filter(numero=num).first()

        if not pront:
            messages.warning(request, f"Prontuário {num} não encontrado.")
        elif pront.status != "ocupado" or pront.setor_atual != ui_setor:
            messages.warning(request, f"Prontuário {num} não pertence ao seu setor ou não está ocupado.")
        elif num in lista:
            messages.info(request, f"Prontuário {num} já está no lote.")
        else:
            lista.append(num)
            request.session[key] = lista
            request.session.modified = True
        return redirect("core:criar_lote_devolucao")

    # ── 2. Remover prontuário ───────────────────────────────────────
    if "remover" in request.GET:
        num = request.GET["remover"]
        if num in lista:
            lista.remove(num)
            request.session[key] = lista
            request.session.modified = True
        return redirect("core:criar_lote_devolucao")

    # ── 3. Cadastrar lote ───────────────────────────────────────────
    if request.method == "POST" and "cadastrar" in request.POST:
        if not lista:
            messages.error(request, "Nenhum prontuário selecionado.")
            return redirect("core:criar_lote_devolucao")

        setor_same = Setor.objects.filter(nome__iexact="SAME").first()
        if not setor_same:
            messages.error(request, "Setor SAME não cadastrado.")
            return redirect("core:criar_lote_devolucao")

        obs  = request.POST.get("observacoes", "").strip()
        conflitos = []

        with transaction.atomic():
            # Cria lote (prefixo DEV)
            lote = _criar_lote("devolucao", request.user, obs)

            # Percorre lista de números
            for num in lista:
                pront = (
                    Prontuario.objects
                    .select_for_update()            # lock no registro
                    .filter(numero=num)
                    .first()
                )
                if not pront or pront.status != "ocupado" or pront.setor_atual != ui_setor:
                    conflitos.append(num)
                    continue

                _adicionar_mov_ao_lote(
                    lote          = lote,
                    prontuario    = pront,
                    user          = request.user,
                    setor_origem  = ui_setor,
                    setor_destino = setor_same,
                    obs           = obs
                )

            # Limpa a sessão
            request.session[key] = []
            request.session.modified = True

            # Se todos conflitaram, apaga o lote
            if conflitos and lote.movimentacoes.count() == 0:
                lote.delete()
                messages.error(request, "Nenhum prontuário pôde ser incluído.")
                return redirect("core:criar_lote_devolucao")

        # Mensagens finais
        if conflitos:
            messages.warning(request, "Ignorados: " + ", ".join(conflitos))
        messages.success(
            request,
            f"Lote {lote.numero_lote} criado com {lote.total_itens} prontuário(s)."
        )
        # opcional: registrar_log(request, f"Devolução em lote criada ({lote.numero_lote}).")

        return redirect("core:detalhe_lote", pk=lote.pk)

    # ── 4. GET — Renderiza página ───────────────────────────────────
    prontuarios = Prontuario.objects.filter(numero__in=lista)
    return render(request, "core/nova_devolucao.html", {   # <- nome do template ajustado
        "prontuarios": prontuarios,
        "lista": lista,
    })







def gerar_numero_lote(prefixo="LOT"):
    """
    Gera um identificador único no formato: <PREFIXO>-YYYYMMDD-XYZ
    prefixo: 'SOL' (solicitação), 'ENT' (entrega), 'DEV' (devolução)…
    """
    data_str = datetime.now().strftime("%Y%m%d")
    sufixo = randint(100, 999)
    return f"{prefixo}-{data_str}-{sufixo}"


@login_required
@usuario_interno_required(niveis_permitidos=["setor", "admin", "same"])
@require_http_methods(["GET", "POST"])
def criar_lote_solicitacao(request):
    """
    Permite que o setor atual crie um lote de SOLICITAÇÃO
    (vários prontuários solicitados de uma vez ao SAME).
    """
    key = "lote_solicitacao_prontuarios"
    lista = request.session.get(key, [])
    ui_setor = request.usuario_interno.setor

    # ------------------------------------------------------------------ #
    # 1. Adicionar prontuário digitado
    if request.method == "POST" and "adicionar" in request.POST:
        num = request.POST.get("novo_prontuario", "").strip()
        pront = Prontuario.objects.filter(numero=num).first()

        if not pront:
            messages.warning(request, f"Prontuário {num} não encontrado.")
        elif pront.status != "arquivo":
            messages.warning(request, f"Prontuário {num} está indisponível.")
        elif num not in lista:
            lista.append(num)
            request.session[key] = lista
            request.session.modified = True
        return redirect("core:criar_lote_solicitacao")

    # ------------------------------------------------------------------ #
    # 2. Remover prontuário da lista
    if "remover" in request.GET:
        num = request.GET["remover"]
        if num in lista:
            lista.remove(num)
            request.session[key] = lista
            request.session.modified = True
        return redirect("core:criar_lote_solicitacao")

    # ------------------------------------------------------------------ #
    # 3. Cadastrar o lote
    if request.method == "POST" and "cadastrar" in request.POST:
        if not lista:
            messages.error(request, "Nenhum prontuário selecionado.")
            return redirect("core:criar_lote_solicitacao")

        setor_same = Setor.objects.filter(nome__iexact="SAME").first()
        if not setor_same:
            messages.error(request, "Setor SAME não cadastrado.")
            return redirect("core:criar_lote_solicitacao")

        obs = request.POST.get("observacoes", "")
        lote = LoteMovimentacao.objects.create(
            tipo="solicitacao",
            criado_por=request.user,
            observacoes=obs,
            numero_lote=gerar_numero_lote(prefixo="SOL")
        )

        for num in lista:
            pront = Prontuario.objects.get(numero=num)
            Movimentacao.objects.create(
                lote=lote,
                tipo="solicitacao",
                status="aberta",
                prontuario=pront,
                setor_origem=ui_setor,
                setor_destino=setor_same,
                usuario_solicitante=request.user,
                observacoes=obs,
            )

        # Limpa sessão
        request.session[key] = []
        request.session.modified = True

        messages.success(request, f"Lote {lote.numero_lote} criado com {lote.total_itens} prontuário(s).")
        return redirect("core:detalhe_lote", pk=lote.pk)

    # ------------------------------------------------------------------ #
    # 4. Exibe página
    prontuarios = Prontuario.objects.filter(numero__in=lista)
    return render(request, "core/criar_lote_solicitacao.html", {
        "prontuarios": prontuarios,
        "lista": lista,
    })






@login_required
@usuario_interno_required()
def buscar_paciente(request):
    return render(request, "core/buscar_paciente.html")


@login_required
@usuario_interno_required()
def consultar_paciente_ajax(request):
    numero = request.GET.get("numero", "").strip()
    if not numero.isdigit():
        return JsonResponse({"erro": "Número inválido"})

    conn = AGHUDatabaseConnection()
    res = conn.execute(PacienteQuery.detalhes_por_prontuario(), (int(numero),))
    if not res:
        return JsonResponse({"erro": "Prontuário não encontrado"})

    row = res[0]
    return JsonResponse({
        "nome": row.get("nome", ""),
        "nome_social": row.get("nome_social", "") or "",
        "nascimento": row.get("nascimento", ""),
        "mae": row.get("nome_mae", "")
    })



@login_required
@usuario_interno_required()
def historico_prontuario(request, prontuario_numero):
    prontuario = get_object_or_404(Prontuario, numero=prontuario_numero)
    historico = Movimentacao.objects.filter(prontuario=prontuario).order_by("-data_hora")
    return render(request, "core/historico_prontuario.html", {
        "prontuario": prontuario,
        "historico": historico
    })
    
    
from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils.dateparse import parse_date
from django.contrib.auth.decorators import login_required
from core.decorators import usuario_interno_required
from .models import LogAuditoria

@login_required
@usuario_interno_required(niveis_permitidos=["admin"])
def auditoria_logs(request):
    """Lista os registros de auditoria com filtros por usuário, data, texto, prontuário e lote."""

    q           = request.GET.get("q", "").strip()
    usuario     = request.GET.get("usuario", "").strip()
    di          = request.GET.get("data_inicio", "")
    df          = request.GET.get("data_fim", "")
    prontuario  = request.GET.get("prontuario", "").strip()
    lote        = request.GET.get("lote", "").strip()

    logs = LogAuditoria.objects.select_related("usuario").order_by("-data_hora")

    if q:
        logs = logs.filter(acao__icontains=q)

    if usuario:
        logs = logs.filter(usuario__username__icontains=usuario)

    if prontuario:
        logs = logs.filter(acao__icontains=prontuario)

    if lote:
        logs = logs.filter(acao__icontains=lote)

    if di and (data_inicio := parse_date(di)):
        logs = logs.filter(data_hora__date__gte=data_inicio)

    if df and (data_fim := parse_date(df)):
        logs = logs.filter(data_hora__date__lte=data_fim)

    page_obj = Paginator(logs, 20).get_page(request.GET.get("page"))

    return render(request, "core/auditoria.html", {
        "page_obj": page_obj,
        "query": q,
        "usuario": usuario,
        "data_inicio": di,
        "data_fim": df,
        "prontuario": prontuario,
        "lote": lote,
    })



# ───────── Pacote padrão / terceiros ─────────

def _criar_lote(tipo: str, usuario, observacoes=""):
    """Cria e retorna um LoteMovimentacao no status 'pendente'."""
    return LoteMovimentacao.objects.create(
        tipo=tipo,
        status="pendente",
        criado_por=usuario,
        observacoes=observacoes.strip(),
    )


def _adicionar_mov_ao_lote(lote, prontuario: Prontuario, user, setor_origem, setor_destino, obs=""):
    """Cria uma Movimentacao vinculada a `lote`."""
    return Movimentacao.objects.create(
        lote=lote,
        prontuario=prontuario,
        tipo=lote.tipo,
        status="pendente" if lote.tipo == "devolucao" else "em_preparacao",
        setor_origem=setor_origem,
        setor_destino=setor_destino,
        usuario_solicitante=user,
        observacoes=obs,
    )


@login_required
@usuario_interno_required()
@require_http_methods(["GET", "POST"])
def criar_lote_entrega(request):
    session_key = "lote_entrega_sessao"
    lista = request.session.get(session_key, [])

    # Adiciona prontuário
    if request.method == "POST" and "adicionar" in request.POST:
        numero = request.POST.get("novo_prontuario", "").strip()
        pront = Prontuario.objects.filter(numero=numero).first()

        if not pront:
            messages.warning(request, f"Prontuário {numero} não encontrado.")
        elif pront.status != "arquivo":
            messages.warning(request, f"Prontuário {numero} está indisponível.")
        elif numero in lista:
            messages.info(request, f"Prontuário {numero} já está na lista.")
        else:
            lista.append(numero)
            request.session[session_key] = lista
            request.session.modified = True
        return redirect("core:nova_entrega")

    # Remove prontuário
    if "remover" in request.GET:
        numero = request.GET["remover"]
        if numero in lista:
            lista.remove(numero)
            request.session[session_key] = lista
            request.session.modified = True
        return redirect("core:nova_entrega")

    # Cadastrar lote
    if request.method == "POST" and "cadastrar" in request.POST:
        obs = request.POST.get("observacoes", "").strip()
        setor_destino = request.usuario_interno.setor
        setor_log = Setor.objects.filter(nome__iexact="LOGISTICA").first()

        if not setor_log:
            messages.error(request, "Setor LOGÍSTICA não está cadastrado.")
            return redirect("core:nova_entrega")

        if not lista:
            messages.warning(request, "Nenhum prontuário foi adicionado.")
            return redirect("core:nova_entrega")

        lote = LoteMovimentacao.objects.create(
            tipo="entrega",
            criado_por=request.user,
            observacoes=obs,
            numero=gerar_numero_lote()
        )

        for numero in lista:
            pront = Prontuario.objects.get(numero=numero)
            Movimentacao.objects.create(
                lote=lote,
                tipo="entrega",
                status="em_preparacao",
                prontuario=pront,
                setor_origem=setor_log,
                setor_destino=setor_destino,
                usuario_solicitante=request.user,
                observacoes=obs
            )
        request.session[session_key] = []
        request.session.modified = True
        messages.success(request, f"Lote #{lote.numero} criado com sucesso.")
        return redirect("core:lista_lotes")

    # Exibe página
    prontuarios = Prontuario.objects.filter(numero__in=lista)
    return render(request, "core/nova_entrega.html", {
        "prontuarios": prontuarios,
        "lista": lista
    })





def gerar_numero_lote(prefixo="LOT"):
    """
    Gera um identificador único no formato: <PREFIXO>-YYYYMMDD-XYZ
    prefixo: 'SOL' (solicitação), 'ENT' (entrega), 'DEV' (devolução)…
    """
    data_str = datetime.now().strftime("%Y%m%d")
    sufixo = randint(100, 999)
    return f"{prefixo}-{data_str}-{sufixo}"



from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.contrib import messages
from django.db.models import Q

from core.decorators import usuario_interno_required
from core.models import Prontuario, Movimentacao, LoteMovimentacao, Setor
from .utils import obter_dados_internacao  # 🔁 Import necessário
from core.utils import gerar_numero_lote


@login_required
@usuario_interno_required()
@require_http_methods(["GET", "POST"])
def criar_lote_solicitacao(request):
    """
    Permite que o setor atual crie um lote de SOLICITAÇÃO
    (vários prontuários solicitados de uma vez ao SAME).
    """
    key = "lote_solicitacao_prontuarios"
    lista = request.session.get(key, [])
    ui_setor = request.usuario_interno.setor

    # ------------------------------------------------------------------ #
    # 1. Adicionar prontuário digitado
    if request.method == "POST" and "adicionar" in request.POST:
        num = request.POST.get("novo_prontuario", "").strip()
        pront = Prontuario.objects.filter(numero=num).first()

        if not pront:
            messages.warning(request, f"Prontuário {num} não encontrado.")
        elif pront.status != "arquivo":
            messages.warning(request, f"Prontuário {num} está indisponível.")
        elif num not in lista:
            lista.append(num)
            request.session[key] = lista
            request.session.modified = True
        return redirect("core:criar_lote_solicitacao")

    # ------------------------------------------------------------------ #
    # 2. Remover prontuário da lista
    if "remover" in request.GET:
        num = request.GET["remover"]
        if num in lista:
            lista.remove(num)
            request.session[key] = lista
            request.session.modified = True
        return redirect("core:criar_lote_solicitacao")

    # ------------------------------------------------------------------ #
    # 3. Cadastrar o lote
    if request.method == "POST" and "cadastrar" in request.POST:
        if not lista:
            messages.error(request, "Nenhum prontuário selecionado.")
            return redirect("core:criar_lote_solicitacao")

        setor_same = Setor.objects.filter(nome__iexact="SAME").first()
        if not setor_same:
            messages.error(request, "Setor SAME não cadastrado.")
            return redirect("core:criar_lote_solicitacao")

        obs = request.POST.get("observacoes", "")
        lote = LoteMovimentacao.objects.create(
            tipo="solicitacao",
            criado_por=request.user,
            observacoes=obs,
            numero_lote=gerar_numero_lote(prefixo="SOL")
        )

        for num in lista:
            pront = Prontuario.objects.get(numero=num)

            # Verifica internação via AGHU
            dados = obter_dados_internacao(pront.numero)
            internado = dados.get("internado", False)

            Movimentacao.objects.create(
                lote=lote,
                tipo="solicitacao",
                status="aberta",
                prontuario=pront,
                setor_origem=ui_setor,
                setor_destino=setor_same,
                usuario_solicitante=request.user,
                observacoes=obs,
                internado=internado  # 🔁 campo que define se tem 5 ou 31 dias de prazo
            )

        # Limpa sessão
        request.session[key] = []
        request.session.modified = True

        messages.success(request, f"Lote {lote.numero_lote} criado com {lote.total_itens} prontuário(s).")
        return redirect("core:detalhe_lote", pk=lote.pk)

    # ------------------------------------------------------------------ #
    # 4. Exibe página
    prontuarios = Prontuario.objects.filter(numero__in=lista)
    return render(request, "core/criar_lote_solicitacao.html", {
        "prontuarios": prontuarios,
        "lista": lista,
    })




@login_required
@usuario_interno_required()
@require_POST
def confirmar_coleta_solicitacao(request, pk):
    """LOGÍSTICA confirma a coleta de um prontuário para entrega"""
    mov = get_object_or_404(Movimentacao, pk=pk, tipo="solicitacao", status="pendente")

    setor_usuario = request.usuario_interno.setor
    if setor_usuario.nome.upper() != "LOGISTICA":
        messages.error(request, "Apenas o setor LOGÍSTICA pode confirmar essa coleta.")
        return redirect("core:painel_logistica")

    mov.status = "em_deslocamento"
    mov.usuario_entregador = request.user
    mov.data_hora = now()
    mov.save()

    messages.success(request, f"Coleta do prontuário {mov.prontuario.numero} confirmada.")
    return redirect("core:painel_logistica")





# from django.db import transaction
# from django.utils.timezone import now
# from django.contrib.auth.decorators import login_required
# from django.views.decorators.http import require_POST
# from django.shortcuts import get_object_or_404, redirect
# from django.contrib import messages

# from core.models import LoteMovimentacao, Movimentacao
# from core.decorators import usuario_interno_required
# from core.utils import registrar_log


# @login_required
# @usuario_interno_required(niveis_permitidos=["logistica"])
# @require_POST
# @transaction.atomic
# def coletar_lote_logistica(request, pk):
#     """
#     LOGÍSTICA coleta TODOS os itens de um lote de DEVOLUÇÃO.
#     Aceita lote 'aberta' ou 'pendente'. Ao coletar, itens ficam
#     'em_deslocamento' e o lote idem; prontuário vai para 'em_transito'.
#     """
#     lote = get_object_or_404(
#         LoteMovimentacao,
#         pk=pk,
#         tipo="devolucao",          # só devolução
#         status__in=["aberta", "pendente"],
#     )

#     ts = now()

#     # Itens elegíveis (lock + evita N+1 usando setor_origem)
#     movs = (
#         lote.movimentacoes
#             .select_for_update()
#             .select_related("prontuario", "setor_origem")
#             .filter(tipo="devolucao", status__in=["aberta", "pendente"])
#     )

#     if not movs.exists():
#         messages.warning(request, "Nenhum item elegível para coleta.")
#         return redirect("core:painel_logistica")

#     coletados = 0
#     for mov in movs:
#         mov.status = "em_deslocamento"
#         mov.usuario_entregador = request.user
#         mov.data_hora = ts  # se não quiser que 'coleta' conte como último mov., remova esta linha
#         mov.save(update_fields=["status", "usuario_entregador", "data_hora"])
#         coletados += 1

#         pront = mov.prontuario
#         # idempotente
#         if pront.status != "em_transito" or pront.setor_atual_id != mov.setor_origem_id:
#             pront.status = "em_transito"
#             pront.setor_atual = mov.setor_origem
#             pront.save(update_fields=["status", "setor_atual"])

#     # Lote em deslocamento (carimba saída se o campo existir)
#     changed = []
#     if lote.status != "em_deslocamento":
#         lote.status = "em_deslocamento"
#         changed.append("status")
#     if hasattr(lote, "data_hora_saida"):
#         lote.data_hora_saida = ts
#         changed.append("data_hora_saida")
#     if changed:
#         lote.save(update_fields=changed)

#     registrar_log(
#         request,
#         acao="Coleta de devolução",
#         descricao=f"Lote {lote.numero_lote} coletado pela logística ({coletados} item(ns)).",
#     )
#     messages.success(request, f"Lote {lote.numero_lote} coletado.")
#     return redirect("core:painel_logistica")

@login_required
@usuario_interno_required(niveis_permitidos=["logistica", "admin"])
@require_POST
@transaction.atomic
def coletar_lote_logistica(request, pk):
    lote = get_object_or_404(LoteMovimentacao, pk=pk, tipo="devolucao", status__in=["pendente","aberta"])

    movs = (Movimentacao.objects
            .select_for_update()
            .select_related("prontuario","setor_destino")
            .filter(lote=lote, tipo="devolucao", status__in=["aberta","pendente"]))

    ids = request.POST.getlist("mov_ids") or request.POST.getlist("mov_ids[]")
    if not ids:
        messages.warning(request, "Selecione pelo menos um prontuário para coletar.")
        return redirect("core:detalhe_lote", pk=pk)

    selecionadas = movs.filter(id__in=ids)
    nao_selecionadas = movs.exclude(id__in=ids)

    ts = now()
    coletados = 0

    # Selecionadas -> em_deslocamento (voltando ao SAME)
    for m in selecionadas:
        m.status = "em_deslocamento"
        m.usuario_entregador = request.user
        m.save(update_fields=["status","usuario_entregador"])
        p = m.prontuario
        p.status = "em_deslocamento"
        p.setor_atual = m.setor_destino  # SAME
        p.save(update_fields=["status","setor_atual"])
        coletados += 1

    # NÃO selecionadas -> Pendências (não devolvido / não coletado)
    for m in nao_selecionadas:
        m.lote = None
        m.status = "pendente"
        m.anexar_observacao(request.user, "Não devolvido (não coletado) — ficou no setor.")
        m.save(update_fields=["lote","status","observacoes"])

    if coletados and lote.status != "em_deslocamento":
        lote.status = "em_deslocamento"
        lote.save(update_fields=["status"])
    else:
        lote.atualizar_status_por_movimentacoes()

    messages.success(request, f"{coletados} item(ns) coletado(s). Não coletados foram para Pendências.")
    return redirect("core:detalhe_lote", pk=lote.pk)





from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.utils.timezone import now
from django.views.decorators.http import require_POST

from core.decorators import usuario_interno_required
from core.models import LoteMovimentacao, Movimentacao

@login_required
@usuario_interno_required(niveis_permitidos=["logistica"])
@require_POST
@transaction.atomic
def confirmar_entrega_lote(request, pk):
    """
    Logística confirma a SAÍDA das entregas do lote.
    Move movs elegíveis para 'em_deslocamento' e coloca o prontuário em 'em_deslocamento'.
    NÃO regrava data_hora (criação). Se quiser carimbar saída, usar Lote.data_hora_saida.
    """
    lote = get_object_or_404(
        LoteMovimentacao,
        pk=pk,
        tipo="entrega",
        status__in=["pendente", "em_preparacao", "em_deslocamento"],
    )

    # Se vier lista de selecionados (checkbox), respeita; senão pega os elegíveis do lote
    mov_ids = request.POST.getlist("mov_ids")
    movs_qs = (
        Movimentacao.objects
        .select_for_update()
        .select_related("prontuario")
        .filter(lote=lote, tipo="entrega", status__in=["pendente", "em_preparacao"])
    )
    if mov_ids:
        movs_qs = movs_qs.filter(pk__in=mov_ids)

    if not movs_qs.exists():
        messages.warning(request, "Nenhuma movimentação elegível para saída.")
        return redirect("core:detalhe_lote", pk=pk)

    ts = now()
    alterados = 0
    for mov in movs_qs:
        # movimentação vai para a rua
        mov.status = "em_deslocamento"
        mov.usuario_entregador = request.user
        mov.save(update_fields=["status", "usuario_entregador"])

        # prontuário: está em deslocamento (saiu do SAME, ainda não chegou ao destino)
        pront = mov.prontuario
        pront.status = "em_deslocamento"        # <- status válido no modelo
        pront.setor_atual = mov.setor_origem    # permanece atrelado à origem enquanto está na rua
        pront.save(update_fields=["status", "setor_atual"])
        alterados += 1

    # Se quiser carimbar a saída do lote, use o campo do lote:
    if lote.data_hora_saida is None:
        lote.data_hora_saida = ts
        lote.save(update_fields=["data_hora_saida"])

    # Deixa a regra central definir o status do lote (prioridade: concluída > em_deslocamento > em_preparacao > pendente)
    lote.atualizar_status_por_movimentacoes()

    messages.success(request, f"{alterados} prontuário(s) saíram para entrega.")
    return redirect("core:detalhe_lote", pk=lote.pk)







# from django.contrib import messages
# from django.contrib.auth.decorators import login_required
# from django.shortcuts import get_object_or_404, redirect, render
# from django.utils import timezone
# from core.decorators import usuario_interno_required
# from core.models import LoteMovimentacao

# @login_required
# @usuario_interno_required(niveis_permitidos=["setor", "admin", "same"])
# def confirmar_recebimento_lote(request, pk):
#     lote = get_object_or_404(LoteMovimentacao, pk=pk, status="em_deslocamento")

#     usuario_setor = getattr(request.user, "usuariosetor", None)

#     if not usuario_setor:
#         messages.error(request, "Você não tem permissão para confirmar este lote.")
#         return redirect("core:minhas_movimentacoes")

#     # Permitir admin e same confirmarem qualquer lote, outros só se o setor_destino for igual
#     if usuario_setor.nivel_acesso not in ["admin", "same"] and lote.setor_destino != usuario_setor.setor:
#         messages.error(request, "Você não tem permissão para confirmar este lote.")
#         return redirect("core:minhas_movimentacoes")

#     movimentacoes = lote.movimentacoes.filter(status="em_deslocamento")

#     if request.method == "POST":
#         if not movimentacoes.exists():
#             messages.warning(request, "Não há movimentações para confirmar neste lote.")
#             return redirect("core:minhas_movimentacoes")

#         for mov in movimentacoes:
#             mov.status = "concluida"  # Atualiza o status para concluída
#             mov.usuario_recebedor = request.user
#             mov.data_hora_finalizacao = timezone.now()
#             mov.save(update_fields=["status", "usuario_recebedor", "data_hora_finalizacao"])

#             pront = mov.prontuario
#             pront.status = "ocupado"
#             pront.setor_atual = lote.setor_destino
#             pront.save(update_fields=["status", "setor_atual"])

#         lote.atualizar_status_por_movimentacoes()
#         messages.success(request, f"{movimentacoes.count()} movimentação(ões) confirmada(s) com sucesso.")
#         return redirect("core:minhas_movimentacoes")

#     # Se não for POST, renderiza detalhe do lote (caso deseje detalhar confirmação)
#     return render(request, "core/detalhe_lote.html", {
#         "lote": lote,
#         "movimentacoes": movimentacoes,
#         "modo_confirmar_recebimento": True,
#     })

# core/views.py  (FUNÇÃO DE RECEBIMENTO NO SETOR DESTINO)

# @login_required
# @usuario_interno_required(niveis_permitidos=["setor", "same", "admin"])
# @require_POST
# @transaction.atomic
# def confirmar_recebimento_lote(request, pk):
#     lote = get_object_or_404(LoteMovimentacao, pk=pk, tipo="entrega", status="em_deslocamento")

#     movs = (Movimentacao.objects
#             .select_for_update()
#             .select_related("prontuario")
#             .filter(lote=lote, tipo="entrega", status="em_deslocamento"))

#     ids = request.POST.getlist("mov_ids") or request.POST.getlist("mov_ids[]")
#     selecionadas = movs.filter(id__in=ids)
#     nao_selecionadas = movs.exclude(id__in=ids)

#     ts = now()
#     recebidas = 0

#     # Selecionadas -> CONCLUÍDA (ocupado no setor destino)
#     for m in selecionadas:
#         m.status = "concluida"
#         m.usuario_recebedor = request.user
#         m.data_hora_finalizacao = ts
#         m.save(update_fields=["status", "usuario_recebedor", "data_hora_finalizacao"])

#         pront = m.prontuario
#         # garante setor_atual + posse com um único save
#         pront.status = "ocupado"
#         pront.setor_atual = m.setor_destino
#         if not getattr(pront, "em_posse_desde", None):
#             pront.em_posse_desde = ts
#         pront.save(update_fields=["status", "setor_atual", "em_posse_desde"])

#         recebidas += 1

#     # NÃO selecionadas -> Pendências
#     for m in nao_selecionadas:
#         m.lote = None
#         m.status = "pendente"
#         m.anexar_observacao(request.user, "Não entregue no recebimento do lote.")
#         m.save(update_fields=["lote", "status", "observacoes"])

#     lote.atualizar_status_por_movimentacoes()
#     messages.success(request, f"{recebidas} prontuário(s) recebidos. Não recebidos foram enviados para Pendências.")
#     return redirect("core:detalhe_lote", pk=lote.pk)

from django.utils.timezone import now
from django.db import transaction
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from core.models import LoteMovimentacao, Movimentacao

@login_required
@usuario_interno_required(niveis_permitidos=["setor", "same", "admin"])
@require_POST
@transaction.atomic
def confirmar_recebimento_lote(request, pk):
    lote = get_object_or_404(LoteMovimentacao, pk=pk, tipo="entrega", status="em_deslocamento")
    movs = Movimentacao.objects.select_for_update().select_related("prontuario").filter(
        lote=lote, tipo="entrega", status="em_deslocamento"
    )

    ids = request.POST.getlist("mov_ids")
    selecionadas = movs.filter(id__in=ids)
    nao_selecionadas = movs.exclude(id__in=ids)

    ts = now()
    recebidas = 0

    # Selecionadas -> concluídas
    for m in selecionadas:
        m.status = "concluida"
        m.usuario_recebedor = request.user
        m.data_hora_finalizacao = ts
        m.save(update_fields=["status", "usuario_recebedor", "data_hora_finalizacao"])

        pront = m.prontuario
        pront.status = "ocupado"
        pront.setor_atual = m.setor_destino
        if hasattr(pront, "iniciar_posse"):
            pront.iniciar_posse(ts)
        else:
            pront.save(update_fields=["status", "setor_atual"])
        recebidas += 1

    # NÃO selecionadas -> Pendências (sem lote + status pendente)
    faltantes = nao_selecionadas.count()
    for m in nao_selecionadas:
        m.lote = None
        m.status = "pendente"
        obs = "Não entregue no recebimento do lote."
        try:
            m.anexar_observacao(request.user, obs)
        except Exception:
            anterior = (m.observacoes or "").strip()
            m.observacoes = (anterior + "\n" if anterior else "") + obs
        m.save(update_fields=["lote", "status", "observacoes"])

    # Atualiza status do lote
    lote.atualizar_status_por_movimentacoes()

    # Mensagens ao usuário
    if recebidas:
        messages.success(request, f"{recebidas} prontuário(s) recebidos com sucesso.")
    if faltantes:
        messages.warning(
            request,
            f"{faltantes} item(ns) NÃO foram marcados e foram enviados para Pendências. "
            "Procure o SAME para resolver."
        )

    return redirect("core:detalhe_lote", pk=lote.pk)





@login_required
@usuario_interno_required(niveis_permitidos=["logistica", "admin"])
@require_POST
@transaction.atomic
def entregar_lote_logistica(request, pk):
    lote = get_object_or_404(LoteMovimentacao, pk=pk, tipo="entrega", status="pendente")

    movs = (Movimentacao.objects
            .select_for_update()
            .select_related("prontuario")
            .filter(lote=lote, tipo="entrega", status__in=["pendente", "em_preparacao"]))

    ids = request.POST.getlist("mov_ids") or request.POST.getlist("mov_ids[]")
    if not ids:
        messages.warning(request, "Selecione ao menos um prontuário.")
        return redirect("core:detalhe_lote", pk=pk)

    selecionadas = movs.filter(id__in=ids)
    nao_selecionadas = movs.exclude(id__in=ids)

    ts = now()
    enviadas = 0

    # Selecionadas -> em_deslocamento
    for m in selecionadas:
        m.status = "em_deslocamento"
        m.usuario_entregador = request.user
        m.save(update_fields=["status", "usuario_entregador"])
        p = m.prontuario
        p.status = "em_deslocamento"
        p.setor_atual = m.setor_destino
        p.save(update_fields=["status", "setor_atual"])
        enviadas += 1

    # NÃO selecionadas -> Pendências (sem lote + pendente)
    for m in nao_selecionadas:
        m.lote = None
        m.status = "pendente"
        m.anexar_observacao(request.user, "Não entregue pela Logística.")
        m.save(update_fields=["lote", "status", "observacoes"])

    lote.atualizar_status_por_movimentacoes()
    messages.success(request, f"{enviadas} prontuário(s) enviados. Não enviados foram para Pendências.")
    return redirect("core:detalhe_lote", pk=pk)


# Lista de Lotes
@login_required
@usuario_interno_required()
def lista_lotes(request):
    q = request.GET.get("q", "").strip()
    tipo = request.GET.get("tipo", "").strip()

    lotes = LoteMovimentacao.objects.all()
    if q:
        lotes = lotes.filter(numero_lote__icontains=q)
    if tipo:
        lotes = lotes.filter(tipo=tipo)

    page_obj = Paginator(lotes, 20).get_page(request.GET.get("page"))
    return render(request, "core/lotes.html", {
        "lotes": page_obj,
        "query": q,
        "tipo": tipo,
    })




# core/views.py
@login_required
@usuario_interno_required(niveis_permitidos=["logistica", "admin"])
def painel_logistica(request):
    lotes = (
        LoteMovimentacao.objects
        .select_related("setor_origem", "setor_destino", "criado_por")
        .prefetch_related(
            Prefetch(
                "movimentacoes",
                queryset=Movimentacao.objects.select_related(
                    "prontuario", "setor_origem", "setor_destino"
                )
            )
        )
        .filter(
            # ENTREGA: inalterado
            Q(tipo="entrega",   status__in=["pendente", "em_deslocamento", "em_transito"]) |
            # DEVOLUÇÃO: passamos a incluir ABERTA
            Q(tipo="devolucao", status__in=["aberta", "pendente", "em_deslocamento"])
        )
        .order_by("-criado_em")
    )

    movimentacoes_logistica = (
        Movimentacao.objects
        .filter(usuario_solicitante=request.user)
        .select_related("lote", "prontuario", "setor_origem", "setor_destino")
        .order_by("-data_hora")[:20]
    )
    return render(
        request, "core/painel_logistica.html",
        {"lotes": lotes, "movimentacoes_logistica": movimentacoes_logistica},
    )




# from datetime import timedelta

# from django.contrib.auth.decorators import login_required
# from django.core.paginator import Paginator
# from django.db.models import Q, Exists, OuterRef, Prefetch
# from django.db.models.functions import Coalesce
# from django.shortcuts import render
# from django.utils import timezone

# from core.decorators import usuario_interno_required
# from core.models import LoteMovimentacao, Movimentacao


# @login_required
# @usuario_interno_required()
# def movimentacoes(request):
#     """
#     Lista de lotes (entrega e devolução) com filtros e paginação.
#     Mantém os filtros na paginação via querystring construída na view.
#     """
#     q          = (request.GET.get("q") or "").strip()
#     tipo       = (request.GET.get("tipo") or "").strip()
#     status     = (request.GET.get("status") or "").strip()
#     lote_num   = (request.GET.get("lote") or "").strip()
#     atraso     = (request.GET.get("atraso") or "").strip()       # "1" = apenas atrasados
#     show_empty = request.GET.get("show_empty") == "1"            # exibir ENT sem itens presentes

#     DEV_ABERTOS = ["aberta", "pendente", "em_preparacao", "em_deslocamento", "em_transito"]

#     # Base com prefetch para evitar N+1
#     qs = (
#         LoteMovimentacao.objects
#         .select_related("setor_origem", "setor_destino")
#         .prefetch_related(
#             Prefetch(
#                 "movimentacoes",
#                 queryset=Movimentacao.objects.select_related(
#                     "prontuario", "setor_origem", "setor_destino"
#                 ).order_by("-data_hora")
#             )
#         )
#         .order_by("-criado_em")
#     )

#     # Filtros de formulário
#     if lote_num:
#         qs = qs.filter(numero_lote__icontains=lote_num)
#     if tipo:
#         qs = qs.filter(tipo=tipo)
#     if status:
#         qs = qs.filter(status=status)
#     if q:
#         qs = qs.filter(
#             Q(movimentacoes__prontuario__numero__icontains=q) |
#             Q(movimentacoes__prontuario__paciente_nome__icontains=q)
#         )

#     # ENTREGAS com itens "presentes" (sem devolução posterior)
#     entregas_sem_devolucao = (
#         Movimentacao.objects
#         .filter(lote=OuterRef("pk"), tipo="entrega")
#         .annotate(edt=Coalesce("data_hora_finalizacao", "data_hora"))
#         .filter(
#             ~Exists(
#                 Movimentacao.objects
#                 .annotate(ddt=Coalesce("data_hora_finalizacao", "data_hora"))
#                 .filter(
#                     tipo="devolucao",
#                     prontuario=OuterRef("prontuario"),
#                     ddt__gt=OuterRef("edt"),
#                 )
#             )
#         )
#     )
#     qs = qs.annotate(has_outstanding=Exists(entregas_sem_devolucao))

#     # DEVOLUÇÃO com itens abertos
#     dev_abertas = Movimentacao.objects.filter(
#         lote=OuterRef("pk"),
#         tipo="devolucao",
#         status__in=DEV_ABERTOS,
#     )
#     qs = qs.annotate(has_dev_aberta=Exists(dev_abertas))

#     # Navegação simples: exibir somente "ativos" (a não ser que o usuário tenha filtrado algo)
#     navegacao_simples = not (q or lote_num or status or tipo or atraso)
#     if navegacao_simples and not show_empty:
#         qs = qs.filter(
#             Q(tipo="devolucao", has_dev_aberta=True) |
#             Q(tipo="entrega", has_outstanding=True)
#         )

#     # Apenas atrasados?
#     if atraso == "1":
#         atrasados_subq = (
#             Movimentacao.objects
#             .filter(lote=OuterRef("pk"))
#             .exclude(prontuario__status="arquivo")
#             .filter(status__in=["aberta", "pendente", "em_deslocamento", "em_transito"])
#             .filter(data_hora__lte=timezone.now() - timedelta(days=5))
#         )
#         qs = qs.annotate(tem_atraso=Exists(atrasados_subq)).filter(tem_atraso=True)

#     qs = qs.distinct()

#     # Paginação
#     paginator = Paginator(qs, 10)
#     page_obj = paginator.get_page(request.GET.get("page"))

#     # Contadores/calculados para exibição nos cards
#     for lote in page_obj.object_list:
#         lote.tem_atraso_flag = getattr(lote, "tem_atraso", False)
#         movs = list(getattr(lote, "movimentacoes").all())
#         lote.total_count = len(movs)

#         if lote.tipo == "entrega":
#             # ENT presentes (sem devolução posterior)
#             dev_por_pront = {}
#             for m in movs:
#                 if m.tipo == "devolucao":
#                     ddt = m.data_hora_finalizacao or m.data_hora
#                     dev_por_pront.setdefault(m.prontuario_id, []).append(ddt)

#             presentes = []
#             for m in movs:
#                 if m.tipo != "entrega":
#                     continue
#                 edt = m.data_hora_finalizacao or m.data_hora
#                 devolucoes = dev_por_pront.get(m.prontuario_id, [])
#                 if not any(ddt > edt for ddt in devolucoes):
#                     presentes.append(m)

#             lote.presentes_count = len(presentes)
#             lote.presentes_internados_count = sum(1 for m in presentes if getattr(m, "internado", False))
#             lote.presentes_nao_internados_count = lote.presentes_count - lote.presentes_internados_count

#         else:  # DEVOLUÇÃO
#             devs = [m for m in movs if m.tipo == "devolucao"]
#             pendentes = [m for m in devs if m.status in set(DEV_ABERTOS)]
#             lote.dev_pendentes_count = len(pendentes)
#             lote.dev_internados_count = sum(1 for m in devs if getattr(m, "internado", False))
#             lote.dev_nao_internados_count = len(devs) - lote.dev_internados_count

#     # Monta querystring para manter filtros na paginação
#     params = request.GET.copy()
#     params.pop("page", None)
#     querystring = params.urlencode()

#     return render(
#         request,
#         "core/movimentacoes.html",
#         {
#             "page_obj": page_obj,
#             "querystring": querystring,  # <<<<<< usado nos links de paginação
#             # valores atuais dos filtros (pra manter selecionados na UI)
#             "query": q,
#             "lote_query": lote_num,
#             "status": status,
#             "tipo": tipo,
#             "atraso": atraso,
#             "show_empty": "1" if show_empty else "",
#             "status_choices": LoteMovimentacao.STATUS_CHOICES,
#             "tipo_choices": LoteMovimentacao.TIPO_CHOICES,
#         },
#     )


# core/views.py
from datetime import timedelta
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q, Exists, OuterRef, Prefetch
from django.db.models.functions import Coalesce
from django.shortcuts import render, get_object_or_404
from django.utils import timezone

from core.decorators import usuario_interno_required
from core.models import LoteMovimentacao, Movimentacao


@login_required
@usuario_interno_required()
def movimentacoes(request):
    """
    Lista lotes com contadores e regras:
      - Mostra ENTREGAS somente se houver 'presentes' (entregas sem devolução posterior),
        salvo quando o usuário marcar 'Mostrar lotes vazios (Entrega)'.
      - 'Atraso' = dias_em_posse > (31 se internado, senão 5).
      - 'Pendência de faturamento' = presente internado há ≥30d, tem volume pendente e ainda não sinalizado.
      - Borda vermelha se houver presente atrasado OU pendência de faturamento.
    """
    q          = (request.GET.get("q") or "").strip()
    tipo       = (request.GET.get("tipo") or "").strip()
    status     = (request.GET.get("status") or "").strip()
    lote_num   = (request.GET.get("lote") or "").strip()
    atraso     = (request.GET.get("atraso") or "").strip()  # "1" = apenas atrasados
    show_empty = request.GET.get("show_empty") == "1"

    DEV_ABERTOS = ["aberta", "pendente", "em_preparacao", "em_deslocamento", "em_transito"]

    qs = (
        LoteMovimentacao.objects
        .select_related("setor_origem", "setor_destino")
        .prefetch_related(
            Prefetch(
                "movimentacoes",
                queryset=Movimentacao.objects.select_related(
                    "prontuario", "setor_origem", "setor_destino"
                ).order_by("-data_hora")
            )
        )
        .order_by("-criado_em")
    )

    if lote_num:
        qs = qs.filter(numero_lote__icontains=lote_num)
    if tipo:
        qs = qs.filter(tipo=tipo)
    if status:
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(
            Q(movimentacoes__prontuario__numero__icontains=q) |
            Q(movimentacoes__prontuario__paciente_nome__icontains=q)
        )

    # Subconsulta: ENTREGAS sem devolução posterior (presentes)
    entregas_sem_devolucao = (
        Movimentacao.objects
        .filter(lote=OuterRef("pk"), tipo="entrega")
        .annotate(edt=Coalesce("data_hora_finalizacao", "data_hora"))
        .filter(
            ~Exists(
                Movimentacao.objects
                .annotate(ddt=Coalesce("data_hora_finalizacao", "data_hora"))
                .filter(
                    tipo="devolucao",
                    prontuario=OuterRef("prontuario"),
                    ddt__gt=OuterRef("edt"),
                )
            )
        )
    )
    qs = qs.annotate(has_outstanding=Exists(entregas_sem_devolucao))

    # DEV com itens abertos
    dev_abertas = Movimentacao.objects.filter(
        lote=OuterRef("pk"), tipo="devolucao", status__in=DEV_ABERTOS
    )
    qs = qs.annotate(has_dev_aberta=Exists(dev_abertas))

    # Esconde ENTREGAS sem presentes (a não ser que “mostrar vazios” esteja marcado)
    if not show_empty:
        qs = qs.filter(
            Q(tipo="devolucao", has_dev_aberta=True) |
            Q(tipo="entrega", has_outstanding=True)
        )

    qs = qs.distinct()
    lotes = list(qs)
    agora = timezone.now()

    # Enriquecer cada lote com contadores e flags
    for lote in lotes:
        lote.tem_atraso_flag = False
        movs = list(getattr(lote, "movimentacoes").all())
        lote.total_count = len(movs)

        if lote.tipo == "entrega":
            # Mapa de devoluções por prontuário
            dev_por_pront = {}
            for m in movs:
                if m.tipo == "devolucao":
                    ddt = m.data_hora_finalizacao or m.data_hora
                    dev_por_pront.setdefault(m.prontuario_id, []).append(ddt)

            # Presentes = ENTREGAS que não têm devolução posterior
            presentes = []
            for m in movs:
                if m.tipo != "entrega":
                    continue
                edt = m.data_hora_finalizacao or m.data_hora
                devolucoes = dev_por_pront.get(m.prontuario_id, [])
                if not any(ddt > edt for ddt in devolucoes):
                    presentes.append(m)

            lote.presentes = presentes
            lote.presentes_count = len(presentes)
            lote.presentes_internados_count = sum(1 for m in presentes if m.internado)
            lote.presentes_nao_internados_count = lote.presentes_count - lote.presentes_internados_count

            # -------- AQUI ESTÁ A MUDANÇA: usar base de posse do prontuário --------
            atrasados = 0
            for m in presentes:
                base = m.prontuario.get_base_posse() or (m.data_hora_finalizacao or m.data_hora)
                dias = (agora - base).days if base else 0
                limite = 31 if m.internado else 5
                if dias > limite and m.prontuario.status != "arquivo":
                    atrasados += 1
            lote.presentes_atrasados_count = atrasados
            if atrasados > 0:
                lote.tem_atraso_flag = True

            # “Em faturamento” = já sinalizados
            em_fat = sum(1 for m in presentes if hasattr(m, "sinalizacao_faturamento"))
            lote.em_faturamento_count = em_fat

            # Pendentes p/ faturamento (internado ≥30d, volume pendente, sem sinalização)
            pend_fat = 0
            for m in presentes:
                base = m.prontuario.get_base_posse() or (m.data_hora_finalizacao or m.data_hora)
                dias = (agora - base).days if base else 0
                if not (m.internado and dias >= 30):
                    continue
                pront = m.prontuario
                if hasattr(pront, "volumes_pendentes") and pront.volumes_pendentes(ref_dt=agora) <= 0:
                    continue
                if hasattr(m, "sinalizacao_faturamento"):
                    continue
                pend_fat += 1
            lote.pend_faturamento_count = pend_fat
            if pend_fat > 0:
                lote.tem_atraso_flag = True

        else:
            # Devolução: contadores simples
            devs = [m for m in movs if m.tipo == "devolucao"]
            pendentes = [m for m in devs if m.status in set(DEV_ABERTOS)]
            lote.dev_pendentes_count = len(pendentes)
            lote.dev_internados_count = sum(1 for m in devs if m.internado)
            lote.dev_nao_internados_count = len(devs) - lote.dev_internados_count

    # Apenas atrasados?
    if atraso == "1":
        lotes = [l for l in lotes if getattr(l, "tem_atraso_flag", False)]

    paginator = Paginator(lotes, 10)
    page_obj = paginator.get_page(request.GET.get("page"))

    params = request.GET.copy()
    params.pop("page", None)
    querystring = params.urlencode()

    return render(
        request,
        "core/movimentacoes.html",
        {
            "page_obj": page_obj,
            "querystring": querystring,
            "query": q,
            "lote_query": lote_num,
            "status": status,
            "tipo": tipo,
            "atraso": atraso,
            "show_empty": "1" if show_empty else "",
            "status_choices": LoteMovimentacao.STATUS_CHOICES,
            "tipo_choices": LoteMovimentacao.TIPO_CHOICES,
        },
    )






# views.py
from django.db import transaction
from django.http import JsonResponse
from django.utils.timezone import now
from django.views.decorators.http import require_POST
from django.shortcuts import get_object_or_404
from django.contrib.auth.decorators import login_required

from core.decorators import usuario_interno_required
from core.models import LoteMovimentacao, Movimentacao
from core.utils import registrar_log


@login_required
@usuario_interno_required(niveis_permitidos=["same"])
@require_POST
def finalizar_devolucao_lote(request, pk):
    """
    SAME confirma a 'caixa' de um lote de DEVOLUÇÃO.
    - Conclui todas as movimentações do lote ainda abertas
    - Coloca os prontuários como 'arquivo' no SAME
    - Dá baixa em quaisquer ENTREGAS ativas desses prontuários
    - Fecha lotes de ENT que ficarem sem itens 'presentes'
    - Marca data_hora_chegada do lote de DEV e fecha se vazio
    Idempotente: pode ser chamado de novo sem quebrar estado.
    """
    lote = get_object_or_404(
        LoteMovimentacao,
        pk=pk,
        tipo="devolucao",
    )

    ts = now()
    lotes_entrega_afetados = set()

    with transaction.atomic():
        # 1) Concluir DEV movimentações ainda abertas
        movs = (
            lote.movimentacoes.select_for_update()
            .select_related("prontuario", "lote")
            .filter(status__in=["pendente", "em_preparacao", "em_deslocamento", "em_transito"])
        )

        concluidas = 0
        for mov in movs:
            mov.status = "concluida"
            mov.usuario_recebedor = request.user
            mov.data_hora_finalizacao = ts
            mov.save(update_fields=["status", "usuario_recebedor", "data_hora_finalizacao"])
            concluidas += 1

            # Prontuário volta ao SAME (arquivo)
            pront = mov.prontuario
            if pront.status != "arquivo" or pront.setor_atual_id != mov.setor_destino_id:
                pront.status = "arquivo"
                pront.setor_atual = mov.setor_destino
                pront.save(update_fields=["status", "setor_atual"])

            # 2) Dar baixa em ENTREGAS ativas do mesmo prontuário
            entregas_ativas = (
                Movimentacao.objects.select_for_update()
                .select_related("lote")
                .filter(
                    prontuario=pront,
                    tipo="entrega",
                    status__in=["aberta", "pendente", "em_preparacao", "em_deslocamento", "em_transito"],
                    lote__status__in=["aberta", "pendente", "em_preparacao", "em_deslocamento", "em_transito"],
                )
            )
            for emov in entregas_ativas:
                emov.status = "concluida"
                emov.usuario_finalizador = request.user
                emov.data_hora_finalizacao = ts
                emov.save(update_fields=["status", "usuario_finalizador", "data_hora_finalizacao"])
                if emov.lote_id:
                    lotes_entrega_afetados.add(emov.lote_id)

        # 3) Fechar lotes de ENTREGA que ficaram sem itens presentes
        for lote_id in lotes_entrega_afetados:
            le = LoteMovimentacao.objects.select_for_update().filter(pk=lote_id).first()
            if le:
                le.finalizar_se_vazio()
                if le.status != "concluida":
                    le.atualizar_status_por_movimentacoes()

        # 4) Marcar conferência da caixa (idempotente) e fechar o DEV se possível
        if not lote.data_hora_chegada:
            lote.data_hora_chegada = ts
        lote.finalizar_se_vazio()
        if lote.status != "concluida":
            lote.atualizar_status_por_movimentacoes()
        lote.save(update_fields=["data_hora_chegada", "status"])

    registrar_log(
        request,
        acao="Conferência de caixa (devolução)",
        descricao=f"Lote {lote.numero_lote}: {concluidas} movimentação(ões) concluída(s). Entregas relacionadas encerradas quando aplicável.",
    )

    return JsonResponse({
        "success": True,
        "message": "Devolução conferida. Itens baixados e entregas relacionadas encerradas."
    })







from django.contrib.auth.decorators import login_required
from django.shortcuts import render, get_object_or_404
from core.models import Prontuario

@login_required
def detalhe_prontuario(request, numero):
    """
    Mostra os dados básicos do prontuário e o histórico de movimentações.
    """
    prontuario = get_object_or_404(
        Prontuario.objects.select_related("setor_atual"),  # mantém pré-carregamento válido
        numero=numero,
    )

    movimentacoes = (
        prontuario.movimentacoes
        .select_related("setor_origem", "setor_destino", "lote")
        .order_by("-data_hora")
    )

    return render(
        request,
        "core/detalhe_prontuario.html",
        {"prontuario": prontuario, "movimentacoes": movimentacoes},
    )



@login_required
def detalhes_paciente(request, prontuario):
    """
    Exibe os dados completos do paciente (AGHU) pelo número de prontuário.
    """
    try:
        prontuario_num = int(prontuario)
    except (ValueError, TypeError):
        return render(request, "aghu/detalhes_paciente.html", {
            "paciente": None,
            "erro": "Prontuário inválido."
        })

    conn = AGHUDatabaseConnection()
    sql = PacienteQuery.detalhes_por_prontuario()
    rows = conn.execute(sql, (prontuario_num,))   # já retorna lista de dicts ou registros

    # ** REMOVA ESTA LINHA **
    # conn.close()

    paciente = rows[0] if rows else None

    return render(request, "aghu/detalhes_paciente.html", {
        "paciente": paciente,
        "prontuario": prontuario_num,
        "erro": None if paciente else "Paciente não encontrado.",
    })
    



# from django.shortcuts import get_object_or_404, render
# from django.contrib.auth.decorators import login_required
# from django.db.models import Prefetch
# from core.decorators import usuario_interno_required
# from core.models import LoteMovimentacao, Movimentacao
# from core.utils import obter_dados_internacao


# @login_required
# @usuario_interno_required()
# def detalhe_lote(request, pk):
#     lote = get_object_or_404(
#         LoteMovimentacao.objects.select_related(
#             "setor_origem", "setor_destino", "criado_por"
#         ).prefetch_related(
#             Prefetch(
#                 "movimentacoes",
#                 queryset=Movimentacao.objects.select_related(
#                     "prontuario", "setor_origem", "setor_destino", "lote"
#                 ).order_by("-data_hora")
#             )
#         ),
#         pk=pk,
#     )

#     # Começa SEM filtrar por status (evita “sumir” item com status inesperado/NULL)
#     qs = Movimentacao.objects.select_related(
#         "prontuario", "setor_origem", "setor_destino"
#     ).filter(lote=lote).order_by("-data_hora")

#     # ÚNICA regra de ocultação: em ENTREGAS CONCLUÍDAS, esconda os que já voltaram ao SAME
#     if lote.tipo == "entrega" and lote.status == "concluida":
#         qs = qs.exclude(prontuario__status="arquivo")

#     movimentacoes = list(qs)

#     # Enriquecimento (internação) – opcional
#     for m in movimentacoes:
#         try:
#             dados = obter_dados_internacao(m.prontuario.numero)
#         except Exception:
#             dados = None
#         m.internado = bool(dados)
#         m.dados_internacao = dados

#     return render(
#         request,
#         "core/detalhe_lote.html",
#         {
#             "lote": lote,
#             "movimentacoes": movimentacoes,
#             "movimentacoes_entrega": [],  # mantenho se o template espera
#         },
#     )

# core/views.py
from django.shortcuts import get_object_or_404, render
from django.contrib.auth.decorators import login_required
from django.db.models import Prefetch
from django.utils import timezone

from core.decorators import usuario_interno_required
from core.models import LoteMovimentacao, Movimentacao
from core.utils import obter_dados_internacao  # mantém seu helper

@login_required
@usuario_interno_required()
def detalhe_lote(request, pk):
    """
    Detalhe do lote com:
      - lista de movimentações (sem esconder nada por padrão),
      - cálculo de dias/prazo/atraso por item,
      - exibição de volume do prontuário,
      - preserva fluxos/checkboxes no template.
    NADA altera status automaticamente.
    """
    lote = get_object_or_404(
        LoteMovimentacao.objects.select_related(
            "setor_origem", "setor_destino", "criado_por"
        ).prefetch_related(
            Prefetch(
                "movimentacoes",
                queryset=Movimentacao.objects.select_related(
                    "prontuario", "setor_origem", "setor_destino", "lote"
                ).order_by("-data_hora")
            )
        ),
        pk=pk,
    )

    # Base: todas as movimentações do lote (mantendo comportamento seguro)
    qs = Movimentacao.objects.select_related(
        "prontuario", "setor_origem", "setor_destino"
    ).filter(lote=lote).order_by("-data_hora")

    # ÚNICA ocultação: ENTREGAS CONCLUÍDAS não mostram prontuários já "arquivo"
    if lote.tipo == "entrega" and lote.status == "concluida":
        qs = qs.exclude(prontuario__status="arquivo")

    movimentacoes = list(qs)

    # Enriquecimento seguro (NÃO escrever em propriedades com @property)
    agora = timezone.now()
    for m in movimentacoes:
        # Internação (se tiver seu helper, senão mantém falso)
        try:
            dados = obter_dados_internacao(m.prontuario.numero)
            internado_flag = bool(dados)
        except Exception:
            dados = None
            internado_flag = bool(getattr(m, "internado", False))

        # Base de posse do item (finalização se houver, senão criação)
        base = m.data_hora_finalizacao or m.data_hora
        dias_calc = (agora - base).days if base else 0
        prazo_calc = 31 if internado_flag else 5
        em_atraso_calc = (dias_calc > prazo_calc) and (m.prontuario.status != "arquivo")

        # Atribuições com nomes "livres" (sem sobrescrever @property e sem underscore)
        m.internado_calc = internado_flag
        m.dias_calc = dias_calc
        m.prazo_calc = prazo_calc
        m.em_atraso_calc = em_atraso_calc
        m.dados_internacao = dados

        # Volume atual do prontuário (para exibir no detalhe)
        m.ultimo_volume_calc = getattr(m.prontuario, "ultimo_volume", 0) or 0

        # Se você já marca sinalização de faturamento na Movimentacao, deixa visível:
        m.em_faturamento = bool(getattr(m, "sinalizacao_faturamento_id", None))

        # Observações: deixe como já estão no seu model/campo
        # (não altera)

    # Traz o objeto do usuário interno para o template (caso não esteja no contexto)
    useri = getattr(request, "usuario_interno", None)

    return render(
        request,
        "core/detalhe_lote.html",
        {
            "lote": lote,
            "movimentacoes": movimentacoes,
            "usuario_interno": useri,
        },
    )


@login_required
@usuario_interno_required(niveis_permitidos=["logistica"])
def confirmar_entrega_parcial(request, lote_id):
    lote = get_object_or_404(
        LoteMovimentacao, pk=lote_id, tipo="entrega", status="pendente"
    )
    movimentacoes = lote.movimentacoes.select_related(
        "prontuario", "setor_origem", "setor_destino"
    )

    if request.method == "POST":
        mov_ids = request.POST.getlist("mov_ids")
        selecionadas = movimentacoes.filter(id__in=mov_ids, status="pendente")

        for mov in selecionadas:
            mov.status = "em_deslocamento"
            mov.usuario_entregador = request.user
            mov.data_hora = timezone.now()
            mov.save()

            pront = mov.prontuario
            pront.status = "ocupado"
            pront.save()

        if not movimentacoes.filter(status="pendente").exists():
            lote.status = "em_deslocamento"
            lote.save()

        # Log de auditoria
        if selecionadas.exists():
            registrar_log(
                request,
                f"Entrega parcial confirmada – Lote {lote.numero_lote}",
                descricao=f"{selecionadas.count()} prontuário(s) entregues em lote {lote.numero_lote} para o setor {lote.setor_destino}.",
            )

        messages.success(
            request, f"{selecionadas.count()} prontuário(s) entregues com sucesso."
        )
        return redirect("core:painel_logistica")

    return render(
        request,
        "core/detalhe_lote.html",
        {"lote": lote, "movimentacoes": movimentacoes, "modo_entrega_parcial": True},
    )










@login_required
@usuario_interno_required(niveis_permitidos=["logistica"])
def confirmar_entrega_parcial(request, lote_id):
    lote = get_object_or_404(
        LoteMovimentacao, pk=lote_id, tipo="entrega", status="pendente"
    )
    movimentacoes = lote.movimentacoes.select_related(
        "prontuario", "setor_origem", "setor_destino"
    )

    if request.method == "POST":
        mov_ids = request.POST.getlist("mov_ids")
        selecionadas = movimentacoes.filter(id__in=mov_ids, status="pendente")

        for mov in selecionadas:
            mov.status = "em_deslocamento"
            mov.usuario_entregador = request.user
            mov.data_hora = timezone.now()
            mov.save()

            pront = mov.prontuario
            pront.status = "ocupado"
            pront.save()

        if not movimentacoes.filter(status="pendente").exists():
            lote.status = "em_deslocamento"
            lote.save()

        # Log de auditoria
        if selecionadas.exists():
            registrar_log(
                request,
                f"Entrega parcial confirmada – Lote {lote.numero_lote}",
                descricao=f"{selecionadas.count()} prontuário(s) entregues em lote {lote.numero_lote} para o setor {lote.setor_destino}.",
            )

        messages.success(
            request, f"{selecionadas.count()} prontuário(s) entregues com sucesso."
        )
        return redirect("core:painel_logistica")

    return render(
        request,
        "core/detalhe_lote.html",
        {"lote": lote, "movimentacoes": movimentacoes, "modo_entrega_parcial": True},
    )





from django.utils import timezone
from core.utils import registrar_log  # certifique-se de importar

@login_required
@usuario_interno_required(niveis_permitidos=["logistica"])
def confirmar_entrega_parcial(request, lote_id):
    lote = get_object_or_404(LoteMovimentacao, pk=lote_id, tipo="entrega", status="pendente")
    movimentacoes = lote.movimentacoes.select_related("prontuario", "setor_origem", "setor_destino")

    if request.method == "POST":
        mov_ids = request.POST.getlist("mov_ids")
        selecionadas = movimentacoes.filter(id__in=mov_ids, status="pendente")

        for mov in selecionadas:
            mov.status = "em_deslocamento"
            mov.usuario_entregador = request.user
            mov.data_hora = timezone.now()
            mov.save()

            pront = mov.prontuario
            pront.status = "ocupado"
            pront.save()

        if not movimentacoes.filter(status="pendente").exists():
            lote.status = "em_deslocamento"
            lote.save()

        # ✅ Registra log de auditoria
        if selecionadas.exists():
            registrar_log(
                request,
                f"Entrega parcial confirmada – Lote {lote.numero_lote}",
                descricao=f"{selecionadas.count()} prontuário(s) entregues em lote {lote.numero_lote} para o setor {lote.setor_destino}."
            )

        messages.success(request, f"{selecionadas.count()} prontuário(s) entregues com sucesso.")
        return redirect("core:painel_logistica")

    return render(request, "core/detalhe_lote.html", {
        "lote": lote,
        "movimentacoes": movimentacoes,
        "modo_entrega_parcial": True
    })



# from django.contrib.auth.decorators import login_required
# from django.core.paginator import Paginator
# from django.contrib import messages
# from django.shortcuts import render, redirect
# from django.db.models import Q
# from core.models import LoteMovimentacao, UsuarioSetor
# @login_required
# def minhas_movimentacoes(request):
#     try:
#         usuario_setor = UsuarioSetor.objects.select_related("setor", "usuario").get(usuario=request.user)
#     except UsuarioSetor.DoesNotExist:
#         messages.error(request, "Seu usuário não está vinculado a um setor.")
#         return redirect("core:dashboard")

#     setor_usuario = usuario_setor.setor
#     nivel = usuario_setor.nivel_acesso

#     if nivel == "admin" or setor_usuario.nome.upper() == "SAME":
#         # Mostrar todos os lotes do tipo entrega e devolução, independente do status
#         lotes_qs = LoteMovimentacao.objects.filter(
#             tipo__in=["entrega", "devolucao"]
#         ).order_by("-criado_em")
#     else:
#         # Usuários normais veem só lotes do seu setor destino
#         lotes_qs = LoteMovimentacao.objects.filter(
#             setor_destino=setor_usuario,
#             tipo__in=["entrega", "devolucao"]
#         ).order_by("-criado_em")

#     paginator = Paginator(lotes_qs, 10)
#     page_number = request.GET.get("page")
#     page_obj = paginator.get_page(page_number)

#     for lote in page_obj:
#         lote.tem_atraso_flag = lote.tem_atraso
#         movimentacoes = lote.movimentacoes.all()
#         lote.qtd_internados_count = movimentacoes.filter(internado=True).count()
#         lote.qtd_nao_internados_count = movimentacoes.filter(internado=False).count()

#     context = {
#         "setor": setor_usuario,
#         "lotes": page_obj.object_list,
#         "page_obj": page_obj,
#         "is_paginated": page_obj.has_other_pages(),
#         "paginator": paginator,
#     }
#     return render(request, "core/minhas_movimentacoes.html", context)


# core/views.py (trecho)
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q, Prefetch, Count
from django.shortcuts import render, redirect

from core.models import LoteMovimentacao, Movimentacao, UsuarioSetor


@login_required
def minhas_movimentacoes(request):
    """Lista os lotes relacionados ao usuário e exibe observações por prontuário em um colapse."""
    try:
        usuario_setor = (
            UsuarioSetor.objects
            .select_related("setor", "usuario")
            .get(usuario=request.user)
        )
    except UsuarioSetor.DoesNotExist:
        messages.error(request, "Seu usuário não está vinculado a um setor.")
        return redirect("core:dashboard")

    setor_usuario = usuario_setor.setor
    nivel = usuario_setor.nivel_acesso

    # Base: todos os lotes de entrega/devolução
    base_qs = LoteMovimentacao.objects.filter(
        tipo__in=["entrega", "devolucao"]
    )

    # Se não for admin nem SAME, restringe ao setor destino do usuário
    if not (nivel == "admin" or setor_usuario.nome.upper() == "SAME"):
        base_qs = base_qs.filter(setor_destino=setor_usuario)

    # Otimizações + contadores
    lotes_qs = (
        base_qs
        .select_related("setor_origem", "setor_destino")
        .prefetch_related(
            Prefetch(
                "movimentacoes",
                queryset=(
                    Movimentacao.objects
                    .select_related("prontuario", "setor_origem", "setor_destino")
                    .only(
                        "id", "observacoes", "status", "tipo", "data_hora",
                        "internado",
                        "prontuario__numero", "prontuario__paciente_nome",
                        "setor_origem__nome", "setor_destino__nome",
                    )
                    .order_by("prontuario__numero")
                )
            )
        )
        .annotate(
            # Quantas movimentações do lote têm observação preenchida
            obs_count=Count(
                "movimentacoes",
                filter=Q(movimentacoes__observacoes__isnull=False) &
                       ~Q(movimentacoes__observacoes__exact="")
            ),
            # Total de itens no lote
            total_count=Count("movimentacoes")
        )
        .order_by("-criado_em")
    )

    paginator = Paginator(lotes_qs, 10)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    # Contadores auxiliares por lote (internado / não internado) e flag de atraso
    for lote in page_obj:
        try:
            lote.tem_atraso_flag = lote.tem_atraso  # se o model expõe property/method
        except Exception:
            lote.tem_atraso_flag = False

        movs = list(lote.movimentacoes.all())
        lote.qtd_internados_count = sum(1 for m in movs if getattr(m, "internado", False))
        lote.qtd_nao_internados_count = sum(1 for m in movs if not getattr(m, "internado", False))

    context = {
        "setor": setor_usuario,
        "lotes": page_obj.object_list,
        "page_obj": page_obj,
        "is_paginated": page_obj.has_other_pages(),
        "paginator": paginator,
    }
    return render(request, "core/minhas_movimentacoes.html", context)




from django.db import connections
from aghu.queries import PacienteQuery
from aghu.queries import ConsultasAGHU

def obter_dados_internacao(prontuario):
    with connections['aghudb'].cursor() as cursor:  # <- aqui está o ajuste
        cursor.execute(ConsultasAGHU.verificar_internacao_por_prontuario(), [prontuario])
        row = cursor.fetchone()

    if row:
        return {
            "prontuario": row[0],
            "nome": row[1],
            "data_nascimento": row[2],
            "nome_mae": row[3],
            "data_internacao": row[4],
            "leito": row[5],
            "unidade": row[6],
        }
    return None






from core.models import Prontuario
from aghu.connections import AGHUDatabaseConnection
from aghu.queries import PacienteQuery
from core.utils import obter_dados_internacao
from datetime import datetime

def buscar_ou_criar_prontuario(numero: str):
    numero = (numero or "").strip()
    if not numero:
        return None

    def parse_data(d):
        try:
            return datetime.strptime(d, "%d/%m/%Y").date()
        except Exception:
            return None

    try:
        prontuario = Prontuario.objects.get(numero=numero)
        if not prontuario.paciente_nome or not prontuario.dt_nascimento:
            dados = obter_dados_internacao(numero)
            if dados:
                prontuario.paciente_nome = dados.get("nome") or ""
                prontuario.dt_nascimento = parse_data(dados.get("data_nascimento"))
                prontuario.save()
        return prontuario

    except Prontuario.DoesNotExist:
        try:
            with AGHUDatabaseConnection().cursor as cursor:
                sql = PacienteQuery.detalhes_por_prontuario()
                cursor.execute(sql, [int(numero)])
                row = cursor.fetchone()
                if row:
                    colunas = [col[0] for col in cursor.description]
                    dados = dict(zip(colunas, row))
                else:
                    dados = None
        except Exception:
            dados = None

        if dados:
            nome = (dados.get("nome") or "").strip()
            nome_social = (dados.get("nome_social") or "").strip()
            paciente_nome = nome_social if nome_social else nome
            data_nascimento = parse_data(dados.get("data_nascimento"))

            return Prontuario.objects.create(
                numero=numero,
                paciente_nome=paciente_nome,
                dt_nascimento=data_nascimento
            )

        # Fallback para obter dados de internação
        dados = obter_dados_internacao(numero)
        if dados:
            return Prontuario.objects.create(
                numero=numero,
                paciente_nome=dados.get("nome") or "",
                dt_nascimento=parse_data(dados.get("data_nascimento"))
            )

    return None


from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_http_methods
from django.contrib import messages
from django.db import transaction

from core.models import Prontuario, Movimentacao, Setor, LoteMovimentacao
from core.utils import buscar_ou_criar_prontuario, obter_dados_internacao, gerar_numero_lote, registrar_log
from core.decorators import usuario_interno_required


@login_required
@usuario_interno_required()
@require_http_methods(["GET", "POST"])
def nova_solicitacao(request):
    SESS_LIST = "solic_lote_pronts"
    SESS_TIPO = "solic_lote_tipo"

    lista = request.session.get(SESS_LIST, [])
    tipo_lote_session = request.session.get(SESS_TIPO, "")
    tipo_lote_post = (request.POST.get("tipo_lote") or "").strip()

    # 1. ADICIONAR PRONTUÁRIO
    if request.method == "POST" and "adicionar" in request.POST:
        if tipo_lote_post:
            request.session[SESS_TIPO] = tipo_lote_post
            tipo_lote_session = tipo_lote_post

        numero = (request.POST.get("novo_prontuario") or "").strip()
        if not numero:
            return redirect("core:nova_solicitacao")

        if numero in lista:
            messages.info(request, f"Prontuário {numero} já está na lista.")
            return redirect("core:nova_solicitacao")

        pront = buscar_ou_criar_prontuario(numero)
        if not pront:
            messages.warning(request, f"Prontuário {numero} não encontrado no AGHU.")
            return redirect("core:nova_solicitacao")

        if tipo_lote_session == "devolucao" and pront.status != "ocupado":
            messages.warning(request, f"Prontuário {numero} não pode ser devolvido pois não está com status 'ocupado'.")
            return redirect("core:nova_solicitacao")

        lista.append(numero)
        request.session[SESS_LIST] = lista
        messages.success(request, f"✔️ Prontuário {numero} adicionado.")
        return redirect("core:nova_solicitacao")

    # 2. REMOVER PRONTUÁRIO
    if "remover" in request.GET:
        numero = request.GET["remover"]
        if numero in lista:
            lista.remove(numero)
            request.session[SESS_LIST] = lista
            messages.info(request, f"🗑️ Prontuário {numero} removido.")
        return redirect("core:nova_solicitacao")

    # 3. CRIAR LOTE
    if request.method == "POST" and "cadastrar" in request.POST:
        tipo_lote = tipo_lote_post or tipo_lote_session
        if not lista or not tipo_lote:
            messages.error(request, "Escolha o tipo do lote <strong>e</strong> adicione pelo menos um prontuário.", extra_tags="safe")
            return redirect("core:nova_solicitacao")

        observacoes = (request.POST.get("observacoes") or "").strip()
        setor_usuario = request.usuario_interno.setor

        if tipo_lote == "entrega":
            setor_origem = Setor.objects.filter(nome__iexact="SAME").first()
            setor_destino = setor_usuario
            prefixo = "ENT"
        else:  # devolução
            setor_origem = setor_usuario
            setor_destino = Setor.objects.filter(nome__iexact="SAME").first()
            prefixo = "DEV"

        if not setor_origem or not setor_destino:
            messages.error(request, "Setores de origem ou destino não encontrados.")
            return redirect("core:nova_solicitacao")

        conflitos = []

        with transaction.atomic():
            lote = LoteMovimentacao.objects.create(
                tipo=tipo_lote,
                status="aberta",
                criado_por=request.user,
                observacoes=observacoes,
                numero_lote=gerar_numero_lote(prefixo=prefixo),
                setor_origem=setor_origem,
                setor_destino=setor_destino
            )

            registrar_log(request, f"Lote {lote.numero_lote} criado.", descricao=f"Tipo: {tipo_lote.upper()} | Origem: {setor_origem} | Destino: {setor_destino}")

            for numero in lista:
                pront = buscar_ou_criar_prontuario(numero)
                if not pront:
                    conflitos.append(f"{numero} (não encontrado)")
                    continue

                if tipo_lote == "entrega" and pront.status == "ocupado":
                    conflitos.append(f"{numero} (ocupado)")
                    continue

                if Movimentacao.objects.filter(
                    prontuario=pront,
                    status__in=["aberta", "pendente"],
                    tipo__in=["entrega", "solicitacao"]
                ).exists():
                    conflitos.append(f"{numero} (em movimentação)")
                    continue

                dados_internacao = obter_dados_internacao(pront.numero)
                internado = bool(dados_internacao)

                Movimentacao.objects.create(
                    lote=lote,
                    tipo=tipo_lote,
                    status="aberta",
                    prontuario=pront,
                    setor_origem=setor_origem,
                    setor_destino=setor_destino,
                    usuario_solicitante=request.user,
                    observacoes=observacoes,
                    internado=internado,
                )

                registrar_log(request, f"Prontuário {numero} adicionado ao lote {lote.numero_lote}.")

        request.session.pop(SESS_LIST, None)
        request.session.pop(SESS_TIPO, None)

        if conflitos:
            messages.warning(request, "Ignorados: " + ", ".join(conflitos))

        adicionados = len(lista) - len(conflitos)
        messages.success(
            request,
            f"✔️ Lote <strong>{lote.numero_lote}</strong> criado com sucesso. {adicionados} prontuário(s) incluído(s).",
            extra_tags="safe",
        )
        return redirect("core:detalhe_lote", pk=lote.pk)

    # 4. GET – MOSTRA PRONTUÁRIOS COM DADOS COMPLETOS
    prontuarios = []
    for numero in lista:
        try:
            pront = Prontuario.objects.get(numero=numero)
            dados_internacao = obter_dados_internacao(pront.numero)
            pront.internado = bool(dados_internacao)
            prontuarios.append(pront)
        except Prontuario.DoesNotExist:
            continue

    return render(request, "core/nova_solicitacao.html", {
        "prontuarios": prontuarios,
        "tipo_lote": tipo_lote_session,
    })




# from django.db import transaction
# from django.utils.timezone import now
# from django.shortcuts import get_object_or_404, redirect
# from django.contrib import messages
# from django.contrib.auth.decorators import login_required
# from django.views.decorators.http import require_POST

# from core.decorators import usuario_interno_required
# from core.models import LoteMovimentacao, Movimentacao
# from core.utils import registrar_log

# @login_required
# @usuario_interno_required(niveis_permitidos=["same"])
# @require_POST
# @transaction.atomic
# def confirmar_devolucao_lote(request, pk):
#     """
#     SAME confirma o recebimento (no SAME) de DEVOLUÇÕES selecionadas de um lote.
#     Regras:
#       - Apenas LOTE de DEVOLUÇÃO.
#       - Apenas MOVs em 'em_deslocamento' são elegíveis.
#       - Não altera nenhuma MOV de ENTREGA (para não interferir no fluxo de entrega).
#     """
#     # Para receber no SAME, o estado natural do lote é 'em_deslocamento'
#     lote = get_object_or_404(
#         LoteMovimentacao,
#         pk=pk,
#         tipo="devolucao",
#         status__in=["em_deslocamento", "pendente"],  # se preferir, troque para ["em_deslocamento"]
#     )

#     mov_ids = request.POST.getlist("mov_ids")
#     if not mov_ids:
#         messages.warning(request, "Selecione pelo menos um item para confirmar.")
#         return redirect("core:detalhe_lote", pk=pk)

#     # Elegíveis: APENAS devoluções em deslocamento
#     movs = (
#         Movimentacao.objects
#         .select_for_update()
#         .select_related("prontuario", "setor_destino")
#         .filter(
#             id__in=mov_ids,
#             lote=lote,
#             tipo="devolucao",
#             status="em_deslocamento",
#         )
#     )
#     if not movs.exists():
#         messages.warning(request, "Nenhuma movimentação selecionada está elegível para recebimento.")
#         return redirect("core:detalhe_lote", pk=pk)

#     ts = now()
#     recebidos = 0

#     for mov in movs:
#         # conclui a devolução
#         mov.status = "concluida"
#         mov.usuario_recebedor = request.user
#         mov.data_hora_finalizacao = ts
#         mov.save(update_fields=["status", "usuario_recebedor", "data_hora_finalizacao"])
#         recebidos += 1

#         # prontuário volta ao SAME (ajuste o 'status' se seu domínio usar outro termo)
#         pront = mov.prontuario
#         if getattr(pront, "status", None) is not None:
#             pront.status = "arquivo"
#             pront.setor_atual = mov.setor_destino
#             pront.save(update_fields=["status", "setor_atual"])
#         else:
#             pront.setor_atual = mov.setor_destino
#             pront.save(update_fields=["setor_atual"])

#     # Fecha o lote se não restarem devoluções abertas/pendentes/em trânsito
#     if not lote.movimentacoes.exclude(status="concluida").exists():
#         if lote.status != "concluida":
#             lote.status = "concluida"
#             lote.save(update_fields=["status"])
#     else:
#         # mantém coerência (se quiser, deixe o model recalcular via métodos do seu domínio)
#         if lote.status != "em_deslocamento":
#             lote.status = "em_deslocamento"
#             lote.save(update_fields=["status"])

#     registrar_log(
#         request,
#         acao="Recebimento de devolução",
#         descricao=f"Recebidos {recebidos} item(ns) do lote {lote.numero_lote} no SAME.",
#     )

#     messages.success(request, f"{recebidos} devolução(ões) confirmada(s) no lote {lote.numero_lote}.")
#     return redirect("core:detalhe_lote", pk=lote.pk)


# from django.db import transaction
# from django.utils.timezone import now
# from django.shortcuts import get_object_or_404, redirect
# from django.contrib import messages
# from django.contrib.auth.decorators import login_required
# from django.views.decorators.http import require_POST

# from core.decorators import usuario_interno_required
# from core.models import LoteMovimentacao, Movimentacao
# from core.utils import registrar_log


# @login_required
# @usuario_interno_required(niveis_permitidos=["same"])
# @require_POST
# @transaction.atomic
# def encaminhar_lote_devolucao(request, pk):
#     """
#     SAME encaminha lote de DEVOLUÇÃO para a Logística.
#     ✅ Deixa MOVs elegíveis em 'pendente' (NÃO mexe em prontuário aqui).
#     ✅ Lote fica 'pendente' para aparecer no painel da Logística.
#     """
#     lote = get_object_or_404(
#         LoteMovimentacao,
#         pk=pk,
#         tipo="devolucao",
#         status__in=["aberta", "pendente"],
#     )

#     movs = (
#         lote.movimentacoes
#         .select_for_update()
#         .filter(status__in=["aberta", "pendente"])
#     )
#     if not movs.exists():
#         messages.warning(request, "Lote sem movimentações abertas/pendentes.")
#         return redirect("core:detalhe_lote", pk=pk)

#     alterados = 0
#     for mov in movs:
#         if mov.status != "pendente":
#             mov.status = "pendente"
#             mov.save(update_fields=["status"])
#             alterados += 1

#     if lote.status != "pendente":
#         lote.status = "pendente"
#         lote.save(update_fields=["status"])

#     registrar_log(
#         request,
#         acao="Encaminhar devolução",
#         descricao=f"Lote {lote.numero_lote} de devolução encaminhado para a Logística ({alterados} movs).",
#     )
#     messages.success(request, f"Lote {lote.numero_lote} encaminhado para a Logística.")
#     return redirect("core:painel_logistica")


from django.utils.timezone import now
from django.db import transaction

@login_required
@usuario_interno_required(niveis_permitidos=["same", "admin"])
@require_POST
@transaction.atomic
def confirmar_devolucao_lote(request, pk):
    lote = get_object_or_404(
        LoteMovimentacao,
        pk=pk,
        tipo="devolucao",
        status__in=["em_deslocamento", "pendente"],
    )

    movs = (Movimentacao.objects
            .select_for_update()
            .select_related("prontuario")
            .filter(lote=lote, tipo="devolucao", status="em_deslocamento"))

    # >>> aceita tanto 'mov_ids' quanto 'mov_ids[]'
    ids = request.POST.getlist("mov_ids") or request.POST.getlist("mov_ids[]")

    # >>> se nada foi marcado, NÃO mexa em ninguém
    if not ids:
        messages.warning(request, "Selecione pelo menos um prontuário para confirmar a devolução.")
        return redirect("core:detalhe_lote", pk=lote.pk)

    selecionadas = movs.filter(id__in=ids)
    nao_selecionadas = movs.exclude(id__in=ids)

    ts = now()
    recebidos = 0

    for m in selecionadas:
        m.status = "concluida"
        m.usuario_recebedor = request.user
        m.data_hora_finalizacao = ts
        m.save(update_fields=["status", "usuario_recebedor", "data_hora_finalizacao"])

        pront = m.prontuario
        if hasattr(pront, "encerrar_posse_no_same"):
            pront.encerrar_posse_no_same(setor_same=m.setor_destino, quando=ts)
        else:
            pront.status = "arquivo"
            pront.setor_atual = m.setor_destino
            pront.save(update_fields=["status", "setor_atual"])

        recebidos += 1

    # os não selecionados viram pendências
    for m in nao_selecionadas:
        m.lote = None
        m.status = "pendente"
        obs = "Não devolvido no recebimento do lote."
        try:
            m.anexar_observacao(request.user, obs)
        except Exception:
            anterior = (m.observacoes or "").strip()
            m.observacoes = (anterior + "\n" if anterior else "") + obs
        m.save(update_fields=["lote", "status", "observacoes"])

    lote.atualizar_status_por_movimentacoes()

    messages.success(
        request,
        f"{recebidos} devolução(ões) confirmada(s). "
        "Não devolvidos foram enviados para Pendências."
    )
    return redirect("core:detalhe_lote", pk=lote.pk)





# views_devolucao_encaminhar.py
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from core.decorators import usuario_interno_required
from core.models import LoteMovimentacao
from core.utils import registrar_log


@login_required
@usuario_interno_required(niveis_permitidos=["same"])
@require_POST
@transaction.atomic
def encaminhar_lote_devolucao(request, pk):
    """
    SAME encaminha lote de DEVOLUÇÃO para a Logística.
    - MOVs elegíveis: status 'aberta' ou 'pendente' → ficam 'pendente'
    - Lote: 'aberta'/'pendente' → 'pendente'
    - NÃO altera prontuário aqui (apenas a logística, na coleta).
    """
    lote = get_object_or_404(
        LoteMovimentacao,
        pk=pk,
        tipo="devolucao",
        status__in=["aberta", "pendente"],
    )

    movs = (
        lote.movimentacoes
        .select_for_update()
        .filter(status__in=["aberta", "pendente"])
    )
    if not movs.exists():
        messages.warning(request, "Lote sem movimentações abertas/pendentes.")
        return redirect("core:detalhe_lote", pk=pk)

    alterados = 0
    for mov in movs:
        if mov.status != "pendente":
            mov.status = "pendente"
            mov.save(update_fields=["status"])
            alterados += 1

    if lote.status != "pendente":
        lote.status = "pendente"
        lote.save(update_fields=["status"])

    registrar_log(
        request,
        acao="Encaminhar devolução",
        descricao=f"Lote {lote.numero_lote} encaminhado para Logística ({alterados} movs).",
    )
    messages.success(request, f"Lote {lote.numero_lote} encaminhado para a Logística.")
    return redirect("core:painel_logistica")



from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from core.decorators import usuario_interno_required
from core.models import LoteMovimentacao, Movimentacao
from core.utils import registrar_log


@login_required
@usuario_interno_required()  # injeta request.usuario_interno
@require_POST
def encaminhar_lote(request, pk):
    ui = getattr(request, "usuario_interno", None)
    setor_ok = bool(getattr(ui, "setor", None)) and ui.setor.nome.strip().lower() == "same"
    # ✅ permite SAME e ADMIN do setor SAME
    if not ui or ui.nivel_acesso not in ("same", "admin") or not setor_ok:
        messages.error(request, "Apenas o SAME pode encaminhar o lote.")
        return redirect("core:detalhe_lote", pk=pk)

    lote = get_object_or_404(LoteMovimentacao, pk=pk, tipo="entrega")

    # precisa ter ao menos um item marcado
    mov_ids = request.POST.getlist("mov_ids")
    if not mov_ids:
        messages.warning(request, "Selecione pelo menos um prontuário.")
        # volta no mesmo modo para não perder o contexto
        return redirect(f"{request.path}?modo=encaminhar")

    with transaction.atomic():
        movs = (
            Movimentacao.objects
            .filter(lote=lote, id__in=mov_ids, status__in=["aberta", "pendente"])
            .select_related("prontuario")
        )

        alterados = 0
        for m in movs:
            obs = (request.POST.get(f"obs_{m.id}", "") or "").strip()
            if obs:
                m.observacoes = obs
            # SAME não põe em deslocamento; deixa como pendente
            m.status = "pendente"
            # zera campos de entrega/recebimento, se existirem
            for fld in ("usuario_entregador", "usuario_recebedor", "usuario_finalizador", "data_hora_finalizacao"):
                if hasattr(m, fld):
                    setattr(m, fld, None)
            m.save()
            alterados += 1

        # ❗ o lote PRECISA ficar pendente para aparecer na Logística
        lote.status = "pendente"
        if hasattr(lote, "data_hora_saida"):
            lote.data_hora_saida = None
        if hasattr(lote, "data_hora_chegada"):
            lote.data_hora_chegada = None
        lote.save()

    registrar_log(request, f"Encaminhou {alterados} prontuário(s) do lote {lote.numero_lote} para a Logística.")
    messages.success(request, f"{alterados} prontuário(s) encaminhado(s) para a Logística.")

    # Leva direto para o painel da Logística para confirmar visualmente
    return redirect("core:painel_logistica")






from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.core.paginator import Paginator

from core.decorators import usuario_interno_required
from core.models import LoteMovimentacao, UsuarioSetor


@login_required
@usuario_interno_required()
def devolucao_lote_setor(request):
    """
    Lista lotes de devolução para o setor do usuário logado,
    focando em lotes em status 'em_transito' ou 'pendente'.
    """

    try:
        setor_usuario = UsuarioSetor.objects.get(usuario=request.user).setor
    except UsuarioSetor.DoesNotExist:
        setor_usuario = None

    if not setor_usuario:
        # Se não tiver setor, exibe mensagem e lista vazia
        context = {
            "lotes": [],
            "mensagem": "Seu usuário não está vinculado a um setor.",
        }
        return render(request, "core/devolucao_lote_setor.html", context)

    qs = (
        LoteMovimentacao.objects
        .filter(
            tipo="devolucao",
            status__in=["pendente", "em_transito"],
            movimentacoes__setor_destino=setor_usuario,
        )
        .distinct()
        .order_by("-criado_em")
    )

    # Paginação
    paginator = Paginator(qs, 10)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    context = {
        "lotes": page_obj,
        "setor": setor_usuario,
    }
    return render(request, "core/devolucao_lote_setor.html", context)







# core/views.py
from django.db import transaction
from django.utils import timezone
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages

from core.models import LoteMovimentacao, Movimentacao
from core.decorators import usuario_interno_required
from core.utils import registrar_log


@login_required
@usuario_interno_required()  # mantemos sua checagem padrão
@require_POST
def confirmar_recebimento_parcial(request, lote_id):
    """
    Setor DESTINO confirma o RECEBIMENTO (ENTREGA) de itens SELECIONADOS.
    - Conclui apenas itens elegíveis (em_deslocamento/em_transito).
    - Não altera itens não marcados.
    - Recalcula status do lote no final.
    """
    lote = get_object_or_404(LoteMovimentacao, pk=lote_id, tipo="entrega")

    # setor do usuário
    usuario_interno = getattr(request, "usuario_interno", None)
    setor_user = getattr(usuario_interno, "setor", None)
    if not setor_user:
        messages.error(request, "Seu usuário interno não possui setor configurado.")
        return redirect("core:detalhe_lote", pk=lote_id)

    # setor destino do lote (pego do primeiro movimento)
    first_mov = (
        lote.movimentacoes
        .select_related("setor_destino")
        .order_by("id")
        .first()
    )
    if not first_mov or not first_mov.setor_destino_id:
        messages.error(request, "Lote sem setor de destino definido.")
        return redirect("core:detalhe_lote", pk=lote_id)

    if setor_user.id != first_mov.setor_destino_id:
        messages.warning(request, "Apenas o setor DESTINO pode confirmar o recebimento desta entrega.")
        return redirect("core:detalhe_lote", pk=lote_id)

    mov_ids = request.POST.getlist("mov_ids")
    if not mov_ids:
        messages.warning(request, "Selecione pelo menos um prontuário para confirmar o recebimento.")
        return redirect("core:detalhe_lote", pk=lote_id)

    ts = timezone.now()
    total_ok = 0

    with transaction.atomic():
        movs = (
            lote.movimentacoes.select_for_update()
            .select_related("prontuario", "setor_destino")
            .filter(
                id__in=mov_ids,
                tipo="entrega",
                status__in=["em_deslocamento", "em_transito"],
            )
        )

        if not movs.exists():
            messages.warning(request, "Nenhuma movimentação selecionada está apta para recebimento.")
            return redirect("core:detalhe_lote", pk=lote_id)

        for mov in movs:
            # concluir recebimento
            mov.status = "concluida"
            mov.usuario_recebedor = request.user
            mov.data_hora_finalizacao = ts
            mov.save(update_fields=["status", "usuario_recebedor", "data_hora_finalizacao"])
            total_ok += 1

            # Atualiza o prontuário para o setor destino (mantém fora do SAME)
            pront = mov.prontuario
            # OBS: você usa 'ocupado' no seu fluxo atual; mantendo igual:
            if getattr(pront, "status", None) != "ocupado" or pront.setor_atual_id != mov.setor_destino_id:
                pront.status = "ocupado"
                pront.setor_atual = mov.setor_destino
                pront.save(update_fields=["status", "setor_atual"])

            registrar_log(
                request,
                acao="Recebimento parcial (ENTREGA)",
                descricao=f"Movimentação {mov.id} do lote {lote.numero_lote} recebida pelo setor {mov.setor_destino.nome}.",
            )

        # Recalcula/fecha o lote conforme suas regras utilitárias
        try:
            lote.finalizar_se_vazio()
        except Exception:
            pass
        if getattr(lote, "status", None) != "concluida":
            try:
                lote.atualizar_status_por_movimentacoes()
            except Exception:
                pass

    messages.success(request, f"{total_ok} prontuário(s) recebido(s) com sucesso.")
    return redirect("core:detalhe_lote", pk=lote_id)




from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from core.decorators import usuario_interno_required
from core.models import Movimentacao


@login_required
@usuario_interno_required()       # sem args; já injeta request.usuario_interno
@require_POST
def atualizar_obs_mov(request, pk):
    ui = getattr(request, "usuario_interno", None)
    # só SAME (ou admin do SAME, se quiser abra para admin também)
    if not ui or ui.setor.nome.upper() != "SAME":  # ou: or ui.nivel_acesso not in ["same", "admin"]
        messages.error(request, "Apenas o SAME pode editar observações.")
        return redirect(request.META.get("HTTP_REFERER", reverse("core:lista_lotes")))

    mov = get_object_or_404(Movimentacao.objects.select_related("lote"), pk=pk)
    obs = (request.POST.get("observacoes") or "").strip()
    mov.observacoes = obs or None
    mov.save(update_fields=["observacoes"])

    messages.success(request, "Observação atualizada.")
    # volta para a página de onde veio (ou detalhe do lote)
    return redirect(request.META.get("HTTP_REFERER",
                                     reverse("core:detalhe_lote", args=[mov.lote_id])))


# imports no topo (se ainda não estiverem)
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, redirect
from django.contrib import messages
from django.utils import timezone
from django.db.models import Prefetch

from core.decorators import usuario_interno_required
from core.models import (
    LoteMovimentacao, Movimentacao, SinalizacaoFaturamento
)

@login_required
@usuario_interno_required()
@require_POST
def sinalizar_faturamento_lote(request, lote_id: int):
    """
    Botão do card do lote:
    - Descobre ENTREGAS 'presentes' (sem DEV posterior)
    - Elegíveis: internado, >30d em posse, pront != arquivo, e volume pendente
    - Cria SinalizacaoFaturamento (idempotente) para cada entrega elegível.
    (NÃO confirma volumes aqui)
    """
    useri = getattr(request, "usuario_interno", None)
    if not (useri and useri.nivel_acesso in ("same", "admin")):
        messages.error(request, "Você não tem permissão para sinalizar faturamento.")
        return redirect("core:movimentacoes")

    lote = get_object_or_404(
        LoteMovimentacao.objects.prefetch_related(
            Prefetch(
                "movimentacoes",
                queryset=Movimentacao.objects.select_related(
                    "prontuario", "setor_origem", "setor_destino"
                ).order_by("-data_hora")
            )
        ),
        pk=lote_id
    )

    agora = timezone.now()

    # ENTREGAS presentes (sem devolução posterior)
    presentes = []
    for m in lote.movimentacoes.all():
        if m.tipo != "entrega":
            continue
        edt = m.data_hora_finalizacao or m.data_hora
        devolucao_posterior = Movimentacao.objects.annotate(
            ddt=Coalesce("data_hora_finalizacao", "data_hora")
        ).filter(
            tipo="devolucao",
            prontuario_id=m.prontuario_id,
            ddt__gt=edt,
        ).exists()
        if not devolucao_posterior:
            presentes.append(m)

    criados = 0
    with transaction.atomic():
        for m in presentes:
            p = m.prontuario
            if p.status == "arquivo" or not m.internado:
                continue

            base = p.em_posse_desde or (m.data_hora_finalizacao or m.data_hora)
            if not base:
                continue

            # volumes pendentes conforme regra do modelo
            calc = p.volumes_calculados(ref_dt=agora)
            pend = p.volumes_pendentes(ref_dt=agora)
            dias = (agora - base).days

            if dias > 30 and pend > 0:
                _, created = SinalizacaoFaturamento.objects.get_or_create(
                    movimentacao=m,
                    defaults={"criado_por": request.user}
                )
                if created:
                    criados += 1

    if criados:
        messages.success(request, f"{criados} prontuário(s) enviado(s) para faturamento.")
    else:
        messages.info(request, "Nenhum item elegível para faturamento neste lote.")
    return redirect("core:movimentacoes")
