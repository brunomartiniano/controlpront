# core/context_processors.py

from .models import UsuarioSetor

def usuario_interno_context(request):
    if request.user.is_authenticated:
        try:
            usuario_interno = UsuarioSetor.objects.get(usuario=request.user)
            return {'usuario_interno': usuario_interno}
        except UsuarioSetor.DoesNotExist:
            return {'usuario_interno': None}
    return {'usuario_interno': None}
