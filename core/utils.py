from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import datetime
from typing import Optional

from django.contrib.auth.models import User
from django.db import connections
from django.utils.timezone import now
from django.http import HttpRequest

from core.models import LogAuditoria, Prontuario, LoteMovimentacao
from aghu.queries import PacienteQuery, ConsultasAGHU
from aghu.connections import AGHUDatabaseConnection

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════
# 1) LOG DE AUDITORIA
# ═══════════════════════════════════════════════════════════════
def registrar_log(request: HttpRequest, acao: str, descricao: str = "") -> None:
    ip = request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR") or ""
    LogAuditoria.objects.create(
        usuario=request.user if request.user.is_authenticated else None,
        acao=acao[:255],
        descricao=descricao.strip()[:2000],
        ip=ip[:45],
    )


# ═══════════════════════════════════════════════════════════════
# 2) GERAÇÃO DO NÚMERO DE LOTE
# ═══════════════════════════════════════════════════════════════
def gerar_numero_lote(*, prefixo: str = "LOT") -> str:
    hoje = datetime.today().strftime("%Y%m%d")
    ultimo = (
        LoteMovimentacao.objects
        .filter(numero_lote__startswith=f"{prefixo}-{hoje}")
        .order_by("-numero_lote")
        .first()
    )

    if ultimo:
        try:
            sequencial = int(ultimo.numero_lote.split("-")[-1]) + 1
        except Exception:
            sequencial = 1
    else:
        sequencial = 1

    return f"{prefixo}-{hoje}-{sequencial:03d}"


# ═══════════════════════════════════════════════════════════════
# 3) CONSULTA DE INTERNAÇÃO NO AGHU
# ═══════════════════════════════════════════════════════════════
def obter_dados_internacao(prontuario: int):
    query = ConsultasAGHU.verificar_internacao_por_prontuario()
    with connections['aghu'].cursor() as cursor:
        cursor.execute(query, [prontuario])
        row = cursor.fetchone()

    if not row:
        return None

    def parse_data(data_str):
        try:
            return datetime.strptime(data_str, "%d/%m/%Y").date() if data_str else None
        except (ValueError, TypeError):
            return None

    return {
        "prontuario":      row[0],
        "nome":            row[1],
        "data_nascimento": parse_data(row[2]),
        "nome_mae":        row[3],
        "data_internacao": parse_data(row[4]),
        "leito":           row[5],
        "unidade":         row[6],
    }


# ═══════════════════════════════════════════════════════════════
# 4) BUSCA OU CRIAÇÃO DE PRONTUÁRIO
# ═══════════════════════════════════════════════════════════════
def buscar_ou_criar_prontuario(numero: str | int) -> Prontuario | None:
    numero = str(numero).lstrip("0")
    if not numero.isdigit():
        return None

    pront, created = Prontuario.objects.get_or_create(numero=numero)

    sql = PacienteQuery.detalhes_por_prontuario()
    try:
        with connections['aghu'].cursor() as cursor:
            cursor.execute(sql, [int(numero)])
            row = cursor.fetchone()
            if not row:
                return pront if not created else None
            colunas = [col[0] for col in cursor.description]
            dados = dict(zip(colunas, row))
    except Exception as exc:
        logger.error("AGHU: falha ao consultar prontuário %s – %s", numero, exc, exc_info=True)
        return pront if not created else None

    nome = dados.get("nome") or dados.get("nome_social") or ""
    pront.paciente_nome = nome.strip()
    pront.nome_mae = (dados.get("nome_mae") or "").strip()
    pront.cpf = dados.get("cpf") or ""
    pront.status = pront.status or "arquivo"

    dn = dados.get("data_nascimento")
    if dn:
        try:
            pront.dt_nascimento = datetime.strptime(dn, "%d/%m/%Y").date()
        except ValueError:
            logger.warning("Data de nascimento inválida para prontuário %s: %s", numero, dn)

    dados_internacao = obter_dados_internacao(int(numero))
    pront.internado = bool(dados_internacao)

    pront.save()
    return pront
from django.utils import timezone
from datetime import datetime
from core.models import Prontuario, Movimentacao

def get_base_posse(pront: Prontuario):
    """
    Preferência: usar o campo em_posse_desde.
    Fallback (se quiser): deduzir pela última ENTREGA concluída sem devolução posterior.
    """
    if pront.em_posse_desde:
        return pront.em_posse_desde

    # Fallback seguro (se você optar por não usar em_posse_desde):
    last_entrega = (Movimentacao.objects
        .filter(prontuario=pront, tipo="entrega", status="concluida")
        .order_by("-data_hora_finalizacao")
        .first())
    return last_entrega.data_hora_finalizacao if last_entrega else None


def volumes_calculados(pront: Prontuario, ref_dt=None) -> int:
    """
    Quantos volumes deveriam existir para o ciclo ATUAL de posse.
    """
    if pront.status != "ocupado":
        return 0  # se está no arquivo, não conta volumes do ciclo atual

    base = get_base_posse(pront)
    if not base:
        return 0

    if ref_dt is None:
        ref_dt = timezone.now()

    dias = (ref_dt - base).days
    return max(0, dias // 30)


def volumes_pendentes(pront: Prontuario, ref_dt=None) -> int:
    """
    Quantos volumes faltam 'marcar' (confirmar) em relação ao ultimo_volume persistido.
    """
    calc = volumes_calculados(pront, ref_dt=ref_dt)
    return max(0, calc - (pront.ultimo_volume or 0))
