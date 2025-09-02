# core/models.py
from datetime import timedelta

from django.contrib.auth.models import User
from django.db import models
from django.utils import timezone

# <<< modo teste 1h >>>
# (arquivo core/flags.py deve existir no projeto)
from core.flags import is_test_mode


# =========================
#   Tabelas básicas
# =========================

class Setor(models.Model):
    """Unidade organizacional dentro do hospital."""
    nome = models.CharField(max_length=100, unique=True)
    descricao = models.TextField(blank=True, null=True)

    class Meta:
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class UsuarioSetor(models.Model):
    # OBS: níveis contemplando o que é usado nas views
    NIVEL_CHOICES = [
        ("admin", "Administrador"),
        ("setor", "Setor"),
        ("same", "SAME"),
        ("logistica", "Logística"),
        ("auditoria", "Auditoria"),
        ("atendente", "Atendente"),
    ]

    usuario = models.OneToOneField(User, on_delete=models.CASCADE)
    setor = models.ForeignKey(Setor, on_delete=models.PROTECT)
    nivel_acesso = models.CharField(max_length=20, choices=NIVEL_CHOICES)

    def __str__(self):
        return f"{self.usuario.username} - {self.setor.nome} ({self.get_nivel_acesso_display()})"


# =========================
#   Prontuário
# =========================

class Prontuario(models.Model):
    STATUS_CHOICES = [
        ("arquivo", "No Arquivo (Disponível)"),
        ("em_deslocamento", "Em Deslocamento"),
        ("ocupado", "Com Setor Solicitante"),
    ]

    numero = models.CharField(max_length=50, unique=True)
    paciente_nome = models.CharField(max_length=200)
    nome_mae = models.CharField(max_length=200, blank=True, null=True)
    dt_nascimento = models.DateField(blank=True, null=True)
    setor_atual = models.ForeignKey(Setor, null=True, blank=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="arquivo")

    # >>> Faturamento / ABA <<<
    # Último volume confirmado (permanece mesmo quando volta ao SAME)
    ultimo_volume = models.PositiveIntegerField(default=0)
    # Início da posse atual no setor (usado para contar 30/60/90…)
    em_posse_desde = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["numero"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["ultimo_volume"]),
            models.Index(fields=["em_posse_desde"]),
        ]

    def __str__(self):
        return f"{self.numero} - {self.paciente_nome}"

    # ---------- Helpers de faturamento (não quebram o fluxo atual) ----------

    def get_base_posse(self):
        """
        Data de início da posse.
        Preferência: campo em_posse_desde.
        Fallback: última ENTREGA concluída (se você optar por não preencher o campo).
        """
        if self.em_posse_desde:
            return self.em_posse_desde

        last_entrega = (
            self.movimentacoes
            .filter(tipo="entrega", status="concluida")
            .order_by("-data_hora_finalizacao")
            .first()
        )
        return last_entrega.data_hora_finalizacao if last_entrega else None

    def volumes_calculados(self, ref_dt=None) -> int:
        """
        Quantos volumes o ciclo ATUAL de posse deveria ter.
        - Normal: 1 volume a cada 30 dias.
        - Modo Teste: 1 volume por hora (equivale a '30 dias comprimidos').
        Só conta quando o prontuário está 'ocupado'.
        """
        if self.status != "ocupado":
            return 0
        base = self.get_base_posse()
        if not base:
            return 0
        ref_dt = ref_dt or timezone.now()
        delta = ref_dt - base

        if is_test_mode():
            horas = int(delta.total_seconds() // 3600)
            return max(0, horas)  # 1 vol/hora em teste
        else:
            dias = delta.days
            return max(0, dias // 30)

    def volumes_pendentes(self, ref_dt=None) -> int:
        """Volumes ainda não confirmados em relação ao ultimo_volume persistido."""
        calc = self.volumes_calculados(ref_dt=ref_dt)
        return max(0, calc - (self.ultimo_volume or 0))

    # (opcionais) atalhos usados em views se você quiser:
    def iniciar_posse(self, quando=None):
        """
        Use ao confirmar recebimento de ENTREGA.
        Define 'ocupado' e carimba em_posse_desde se ainda não houver.
        """
        quando = quando or timezone.now()
        self.status = "ocupado"
        if not self.em_posse_desde:
            self.em_posse_desde = quando
        self.save(update_fields=["status", "em_posse_desde"])

    def encerrar_posse_no_same(self, setor_same: Setor, quando=None):
        """
        Use ao concluir DEVOLUÇÃO (retorno ao SAME).
        Mantém ultimo_volume; apenas zera o carimbo da posse.
        """
        quando = quando or timezone.now()
        self.status = "arquivo"
        self.setor_atual = setor_same
        self.em_posse_desde = None
        self.save(update_fields=["status", "setor_atual", "em_posse_desde"])


# =========================
#   Lote de Movimentações
# =========================

class LoteMovimentacao(models.Model):
    TIPO_CHOICES = [
        ("entrega", "Entrega"),
        ("devolucao", "Devolução"),
        ("solicitacao", "Solicitação"),
    ]

    STATUS_CHOICES = [
        ("aberta", "Aberta"),
        ("pendente", "Pendente"),
        ("em_preparacao", "Em Preparação"),
        ("em_deslocamento", "Em Deslocamento"),
        ("concluida", "Concluída"),
    ]

    numero_lote = models.CharField(max_length=32, unique=True, blank=True)
    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="aberta")

    criado_em = models.DateTimeField(auto_now_add=True)
    criado_por = models.ForeignKey(User, on_delete=models.PROTECT, related_name="lotes_criados")
    data_hora_saida = models.DateTimeField(null=True, blank=True)
    data_hora_chegada = models.DateTimeField(null=True, blank=True)

    setor_origem = models.ForeignKey(
        Setor, null=True, blank=True, on_delete=models.PROTECT, related_name="lotes_enviados"
    )
    setor_destino = models.ForeignKey(
        Setor, null=True, blank=True, on_delete=models.PROTECT, related_name="lotes_recebidos"
    )

    observacoes = models.TextField(blank=True)

    class Meta:
        verbose_name = "Lote de Movimentação"
        verbose_name_plural = "Lotes de Movimentação"
        ordering = ["-criado_em"]

    def __str__(self):
        return f"{self.numero_lote} - {self.get_tipo_display()} ({self.get_status_display()})"

    def save(self, *args, **kwargs):
        if not self.numero_lote:
            ano = timezone.now().year
            prefixo = {
                "entrega": "ENT",
                "devolucao": "DEV",
                "solicitacao": "SOL",
            }.get(self.tipo, "LOTE")
            seq = LoteMovimentacao.objects.filter(numero_lote__startswith=f"{prefixo}-{ano}-").count() + 1
            self.numero_lote = f"{prefixo}-{ano}-{seq:04d}"
        super().save(*args, **kwargs)

    @property
    def total_itens(self):
        return self.movimentacoes.count()

    @property
    def concluidos(self):
        return self.movimentacoes.filter(status="concluida").count()

    @property
    def pendentes(self):
        return self.movimentacoes.filter(
            status__in=["aberta", "pendente", "em_preparacao", "em_deslocamento"]
        ).count()

    @property
    def tem_atraso(self):
        """
        Lote está com atraso se existir movimentação ativa (não concluída)
        cujo prontuário não esteja 'arquivo' e esteja em atraso.
        """
        movs_validas = (
            self.movimentacoes
            .exclude(prontuario__status="arquivo")
            .filter(status__in=["aberta", "pendente", "em_preparacao", "em_deslocamento"])
        )
        return any(m.em_atraso for m in movs_validas)

    @property
    def qtd_internados(self):
        return self.movimentacoes.filter(internado=True).exclude(prontuario__status="arquivo").count()

    @property
    def qtd_nao_internados(self):
        return self.movimentacoes.filter(internado=False).exclude(prontuario__status="arquivo").count()

    def atualizar_status_por_movimentacoes(self):
        movs = self.movimentacoes.all()
        if not movs.exists():
            return

        total = movs.count()
        concluidas = movs.filter(status="concluida").count()

        if concluidas == total:
            novo = "concluida"
        elif movs.filter(status="em_deslocamento").exists():
            novo = "em_deslocamento"
        elif movs.filter(status="em_preparacao").exists():
            novo = "em_preparacao"
        elif movs.filter(status__in=["aberta", "pendente"]).exists():
            novo = "pendente"
        else:
            novo = self.status

        if self.status != novo:
            self.status = novo
            self.save(update_fields=["status"])

    def finalizar_se_vazio(self):
        """
        Marca o lote como concluído se não existirem mais movimentações ativas;
        caso contrário, atualiza o status coerente.
        """
        ativos = self.movimentacoes.exclude(status="concluida")
        if not ativos.exists():
            if self.status != "concluida":
                self.status = "concluida"
                self.save(update_fields=["status"])
        else:
            self.atualizar_status_por_movimentacoes()

    def remover_prontuario_de_lotes_ativos(self, prontuario):
        """
        Marca como CONCLUÍDAS todas as movimentações de ENTREGA ativas
        para este prontuário, em lotes não concluídos.
        Usado quando o SAME confirma devolução.
        """
        qs = Movimentacao.objects.filter(
            prontuario=prontuario,
            tipo="entrega",
            status__in=["aberta", "pendente", "em_preparacao", "em_deslocamento"],
            lote__status__in=["aberta", "pendente", "em_preparacao", "em_deslocamento"],
        )
        ts = timezone.now()
        for m in qs.select_related("lote"):
            m.status = "concluida"
            m.data_hora_finalizacao = ts
            m.save(update_fields=["status", "data_hora_finalizacao"])
            if m.lote_id:
                m.lote.atualizar_status_por_movimentacoes()

    # ========= ADIÇÕES NÃO-BREAKING (UI de observações) =========

    @property
    def tem_observacoes(self) -> bool:
        """True se alguma movimentação do lote tem observação preenchida."""
        return self.movimentacoes.exclude(observacoes="").exists()

    @property
    def qtd_com_observacao(self) -> int:
        """Quantidade de movimentações com observação preenchida."""
        return self.movimentacoes.exclude(observacoes="").count()


# =========================
#   Movimentação
# =========================

class Movimentacao(models.Model):
    TIPO_CHOICES = [
        ("solicitacao", "Solicitação"),
        ("entrega", "Entrega"),
        ("devolucao", "Devolução"),
    ]

    STATUS_CHOICES = [
        ("aberta", "Aberta"),
        ("pendente", "Pendente"),
        ("em_preparacao", "Em Preparação"),
        ("em_deslocamento", "Em Deslocamento"),
        ("concluida", "Concluída"),
    ]

    lote = models.ForeignKey(
        LoteMovimentacao, related_name="movimentacoes", on_delete=models.SET_NULL, null=True, blank=True
    )
    prontuario = models.ForeignKey(Prontuario, related_name="movimentacoes", on_delete=models.CASCADE)
    tipo = models.CharField(max_length=20, choices=TIPO_CHOICES, default="solicitacao")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="aberta")

    data_hora = models.DateTimeField(auto_now_add=True)
    data_hora_finalizacao = models.DateTimeField(null=True, blank=True)

    setor_origem = models.ForeignKey(Setor, related_name="movimentacoes_origem", on_delete=models.PROTECT)
    setor_destino = models.ForeignKey(Setor, related_name="movimentacoes_destino", on_delete=models.PROTECT)

    usuario_solicitante = models.ForeignKey(User, related_name="mov_solicitante", on_delete=models.PROTECT)
    usuario_entregador = models.ForeignKey(User, related_name="mov_entregador", null=True, blank=True, on_delete=models.PROTECT)
    usuario_recebedor = models.ForeignKey(User, related_name="mov_recebedor", null=True, blank=True, on_delete=models.PROTECT)
    usuario_finalizador = models.ForeignKey(User, related_name="mov_finalizador", null=True, blank=True, on_delete=models.PROTECT)

    observacoes = models.TextField(blank=True)
    internado = models.BooleanField(default=False)

    class Meta:
        ordering = ["-data_hora"]
        indexes = [
            models.Index(fields=["tipo", "status"]),
            models.Index(fields=["data_hora"]),
            models.Index(fields=["prontuario", "tipo", "status"]),
        ]

    def __str__(self):
        return f"{self.get_tipo_display()} - {self.prontuario.numero} - {self.data_hora.strftime('%d/%m/%Y %H:%M')}"

    @property
    def dias_em_posse(self):
        if self.data_hora:
            return (timezone.now().date() - self.data_hora.date()).days
        return 0

    @property
    def prazo_dias(self):
        # Solicitação não entra em contagem aqui (quem conta é a entrega resultante)
        if self.tipo == "entrega":
            return 31 if self.internado else 5
        if self.tipo == "devolucao":
            return 7
        return 0

    @property
    def em_atraso(self):
        """
        - Não conta atraso se o prontuário já voltou ao 'arquivo' (SAME).
        - Não conta atraso se a movimentação já foi concluída.
        - ENTREGAS:
            * Normal: 5d (não internado) ou 31d (internado).
            * Modo Teste: se internado => 1 hora.
        - DEVOLUÇÃO: 7d (inalterado).
        """
        if self.prontuario.status == "arquivo":
            return False
        if self.status == "concluida":
            return False
        if not self.data_hora:
            return False

        delta = timezone.now() - self.data_hora

        if self.tipo == "entrega":
            if self.internado and is_test_mode():
                limite = timedelta(hours=1)  # <<< modo teste 1h
            else:
                limite = timedelta(days=31 if self.internado else 5)
            return delta > limite

        if self.tipo == "devolucao":
            return delta > timedelta(days=7)

        return False

    # ========= Helpers para observação =========

    @property
    def tem_observacao(self) -> bool:
        return bool((self.observacoes or "").strip())

    def set_observacao(self, texto: str) -> None:
        self.observacoes = (texto or "").strip()
        self.save(update_fields=["observacoes"])

    def anexar_observacao(self, usuario: User, texto: str, com_carimbo: bool = True) -> None:
        texto = (texto or "").strip()
        if not texto:
            return
        if com_carimbo:
            carimbo = timezone.now().strftime("%d/%m/%Y %H:%M")
            autor = getattr(usuario, "username", "sistema")
            linha = f"[{carimbo} — {autor}] {texto}"
        else:
            linha = texto
        anterior = (self.observacoes or "").strip()
        self.observacoes = (anterior + "\n" if anterior else "") + linha
        self.save(update_fields=["observacoes"])


# =========================
#   Auditoria
# =========================

class LogAuditoria(models.Model):
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    acao = models.TextField()
    descricao = models.TextField(null=True, blank=True)
    data_hora = models.DateTimeField(auto_now_add=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-data_hora"]

    def __str__(self):
        usuario = self.usuario.username if self.usuario else "Sistema"
        return f"{usuario} - {self.data_hora.strftime('%d/%m/%Y %H:%M:%S')} - {self.acao}"


# =========================
#   Faturamento (Histórico de volumes) — OPCIONAL
# =========================

class FaturamentoVolume(models.Model):
    STATUS = [
        ("pendente", "Pendente"),
        ("confirmado", "Confirmado"),
        ("ignorado", "Ignorado"),
    ]

    prontuario = models.ForeignKey(Prontuario, on_delete=models.CASCADE, related_name="volumes_faturamento")
    numero = models.PositiveIntegerField()            # 1, 2, 3, ...
    base_posse = models.DateTimeField()               # quando começou a posse
    dias_em_posse = models.PositiveIntegerField()     # snapshot no momento da confirmação
    status = models.CharField(max_length=12, choices=STATUS, default="pendente")

    gerado_em = models.DateTimeField(auto_now_add=True)
    confirmado_em = models.DateTimeField(null=True, blank=True)
    confirmado_por = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        unique_together = [("prontuario", "numero")]
        ordering = ["-gerado_em"]
        indexes = [
            models.Index(fields=["prontuario", "numero"]),
            models.Index(fields=["status"]),
        ]

    def __str__(self):
        return f"{self.prontuario.numero} - Vol.{self.numero:02d} ({self.get_status_display()})"


# =========================
#   Sinalização de Faturamento (NOVO — controle interno SAME)
# =========================

class SinalizacaoFaturamento(models.Model):
    """
    Controle interno do SAME: marca que uma movimentação (ENTREGA presente)
    foi encaminhada para faturamento. 1-para-1 por movimentação.
    """
    movimentacao = models.OneToOneField(
        'core.Movimentacao',
        on_delete=models.CASCADE,
        related_name='sinalizacao_faturamento',
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    criado_por = models.ForeignKey(
        User,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name='sinalizacoes_faturamento_criadas',
    )

    class Meta:
        verbose_name = "Sinalização de Faturamento"
        verbose_name_plural = "Sinalizações de Faturamento"

    def __str__(self):
        return f"Sinalização FAT mov={self.movimentacao_id}"
