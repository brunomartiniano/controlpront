from django.db import models

class Paciente(models.Model):
    nome = models.CharField(max_length=255)
    nome_mae = models.CharField(max_length=255)
    dt_nascimento = models.DateField()
    prontuario = models.CharField(max_length=20)  # campo usado para filtro na consulta
    cpf = models.CharField(max_length=14, blank=True, null=True)

    class Meta:
        managed = False  # Para evitar que Django tente criar/migrar essa tabela
        db_table = 'aip_pacientes'
        app_label = 'aghu'

    def __str__(self):
        return f"{self.nome} - {self.prontuario}"
