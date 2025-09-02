from django.core.management.base import BaseCommand
from core.models import Movimentacao
from core.utils import obter_dados_internacao

class Command(BaseCommand):
    help = "Atualiza o campo 'internado' de todas as movimentações existentes."

    def handle(self, *args, **options):
        movimentacoes = Movimentacao.objects.all()
        total = movimentacoes.count()
        atualizados = 0

        self.stdout.write(f"Iniciando atualização de {total} movimentações...")

        for mov in movimentacoes.iterator():
            dados = obter_dados_internacao(mov.prontuario.numero)
            internado = bool(dados)

            if mov.internado != internado:
                mov.internado = internado
                mov.save(update_fields=['internado'])
                atualizados += 1
                self.stdout.write(f"Atualizado mov ID {mov.id} - internado={internado}")

        self.stdout.write(f"Finalizado. {atualizados} movimentações atualizadas.")
