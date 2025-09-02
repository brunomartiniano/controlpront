# core/decorators.py
from django.shortcuts import redirect
from django.contrib import messages
from functools import wraps
from .models import UsuarioSetor

def usuario_interno_required(niveis_permitidos=None, setores_permitidos=None):
    def decorator(view_func):
        @wraps(view_func)
        def _wrapped_view(request, *args, **kwargs):
            try:
                usuario_interno = UsuarioSetor.objects.get(usuario=request.user)
            except UsuarioSetor.DoesNotExist:
                messages.error(request, "Você não tem permissão para acessar esta funcionalidade.")
                return redirect('core:dashboard')

            nivel_ok = not niveis_permitidos or usuario_interno.nivel_acesso in niveis_permitidos
            setor_ok = not setores_permitidos or usuario_interno.setor.nome.upper() in [s.upper() for s in setores_permitidos]

            if nivel_ok or setor_ok:
                # ✅ Corrigido: adiciona o atributo ao request
                request.usuario_interno = usuario_interno
                return view_func(request, *args, **kwargs)

            messages.error(request, "Você não tem permissão para acessar esta funcionalidade.")
            return redirect('core:dashboard')
        return _wrapped_view
    return decorator
