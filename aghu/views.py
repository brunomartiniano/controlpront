from django.shortcuts import render
from .connections import AGHUDatabaseConnection
from .queries import PacienteQuery
from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from aghu.connections import AGHUDatabaseConnection  # ajuste para onde estiver
from aghu.queries import PacienteQuery               # idem


def lista_pacientes(request):
    conn = AGHUDatabaseConnection()
    query = PacienteQuery.lista_pacientes()
    resultado = conn.execute(query)
    pacientes = resultado if resultado else []

    return render(request, 'aghu/lista_pacientes.html', {
        'pacientes': pacientes
    })



from django.db import connections
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from aghu.queries import PacienteQuery

@login_required
def detalhes_paciente(request, prontuario):
    try:
        prontuario = int(prontuario)
    except (TypeError, ValueError):
        return render(request, "aghu/detalhes_paciente.html",
                      {"paciente": None, "erro": "Prontuário inválido."})

    sql = PacienteQuery.detalhes_por_prontuario()

    with connections["aghu"].cursor() as cur:
        cur.execute(sql, [prontuario])
        row = cur.fetchone()
        paciente = (dict(zip([c[0] for c in cur.description], row))
                    if row else None)

    return render(request, "aghu/detalhes_paciente.html",
                  {"paciente": paciente,
                   "prontuario": prontuario,
                   "erro": None if paciente else "Paciente não encontrado."})




