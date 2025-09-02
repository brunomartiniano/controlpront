from datetime import datetime
from random import randint
from core.models import LogAuditoria

def registrar_log(request, acao):
    """Registra uma ação no log de auditoria com IP do solicitante."""
    ip = request.META.get('REMOTE_ADDR', '')
    LogAuditoria.objects.create(
        usuario=request.user if request.user.is_authenticated else None,
        acao=acao,
        ip=ip
    )

# ──────────────────────────────────────────────────────────────
# NOVA FUNÇÃO: gerar_numero_lote
# ──────────────────────────────────────────────────────────────
def gerar_numero_lote(prefixo="LOT"):
    """
    Gera um identificador único para o lote no formato:
        PREFIXO-YYYYMMDD-XYZ
    Exemplo: ENT-20250617-273
    - prefixo: use 'ENT' para entrega, 'DEV' para devolução, etc.
    """
    data_str = datetime.now().strftime("%Y%m%d")
    sufixo = randint(100, 999)  # aleatório de 100 a 999
    return f"{prefixo}-{data_str}-{sufixo}"
