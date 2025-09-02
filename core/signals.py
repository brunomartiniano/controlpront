# core/signals.py
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from .models import Movimentacao, LoteMovimentacao

@receiver(post_save, sender=Movimentacao)
def fechar_entregas_quando_devolucao_concluida(sender, instance, created, **kwargs):
    # Só roda se for atualização e se for devolução concluída
    if not created and instance.tipo == "devolucao" and instance.status == "concluida":
        lote = instance.lote
        prontuario = instance.prontuario

        # Marca entregas pendentes para o prontuário como concluídas
        lote.remover_prontuario_de_lotes_ativos(prontuario)

        # Para todos lotes de entrega com esse prontuário, finaliza se estiverem vazios
        lotes_entrega = LoteMovimentacao.objects.filter(
            tipo="entrega",
            movimentacoes__prontuario=prontuario,
        ).distinct()
        for lote_entrega in lotes_entrega:
            lote_entrega.finalizar_se_vazio()
