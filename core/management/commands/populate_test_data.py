from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from core.models import Prontuario, Setor, Movimentacao, UsuarioSetor
from django.utils import timezone

class Command(BaseCommand):
    help = 'Popula dados de teste para o sistema'

    def handle(self, *args, **kwargs):
        # Criar Setores
        setor1, _ = Setor.objects.get_or_create(nome='T.I')
        setor2, _ = Setor.objects.get_or_create(nome='Recepção')
        setor3, _ = Setor.objects.get_or_create(nome='Arquivo')

        # Criar Usuário Django e vincular a setor
        usuario, created = User.objects.get_or_create(username='usuario_teste', defaults={
            'first_name': 'Usuário',
            'last_name': 'Teste',
            'email': 'usuario.teste@hospital.gov',
        })
        if created:
            usuario.set_password('senha123')
            usuario.save()

        usuario_setor, _ = UsuarioSetor.objects.get_or_create(
            usuario=usuario,
            defaults={'setor': setor1, 'nivel_acesso': 'admin'}
        )

        # Criar Prontuários
        pront1, _ = Prontuario.objects.get_or_create(numero='12345', paciente_nome='Paciente Exemplo 1')
        pront2, _ = Prontuario.objects.get_or_create(numero='67890', paciente_nome='Paciente Exemplo 2')

        # Criar Movimentações
        mov1, _ = Movimentacao.objects.get_or_create(
            prontuario=pront1,
            setor_origem=setor3,
            setor_destino=setor1,
            usuario_solicitante=usuario,
            tipo='solicitacao',
            data_hora=timezone.now(),
            observacoes='Solicitação inicial para teste',
        )

        mov2, _ = Movimentacao.objects.get_or_create(
            prontuario=pront2,
            setor_origem=setor2,
            setor_destino=setor1,
            usuario_solicitante=usuario,
            tipo='solicitacao',
            data_hora=timezone.now(),
            observacoes='Segunda solicitação para teste',
        )

        self.stdout.write(self.style.SUCCESS('Dados de teste populados com sucesso.'))
