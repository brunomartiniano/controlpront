from django.contrib.auth.views import LoginView, LogoutView
from django.contrib import messages
from django.urls import reverse_lazy
from django.shortcuts import redirect
from core.models import UsuarioSetor
from django.urls import reverse


class SignInView(LoginView):
    template_name = "registration/login.html"

    def get_success_url(self):
        try:
            usuario_setor = UsuarioSetor.objects.get(usuario=self.request.user)
            if usuario_setor.nivel_acesso == 'logistica' or usuario_setor.setor.nome.lower() == 'same':
                return reverse('core:painel_logistica')
        except UsuarioSetor.DoesNotExist:
            pass
        return reverse('core:dashboard')



class SignOutView(LogoutView):
    next_page = reverse_lazy('authentication:login')
    http_method_names = ['post']

    def post(self, request, *args, **kwargs):
        messages.info(request, "Você foi desconectado!")
        return super().post(request, *args, **kwargs)
