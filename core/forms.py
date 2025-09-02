from django import forms
from .models import Movimentacao, Prontuario, Setor

class MovimentacaoForm(forms.ModelForm):
    class Meta:
        model = Movimentacao
        fields = ['prontuario', 'setor_destino', 'observacoes']
        widgets = {
            'prontuario': forms.Select(attrs={'class': 'form-select'}),
            'setor_destino': forms.Select(attrs={'class': 'form-select'}),
            'observacoes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

    def __init__(self, *args, **kwargs):
        setor_origem_padrao = kwargs.pop('setor_origem_padrao', None)
        super().__init__(*args, **kwargs)

        self.fields['prontuario'].label = 'Número do Prontuário'
        self.fields['setor_destino'].label = 'Setor Destino'
        self.fields['observacoes'].label = 'Observações (opcional)'

        self.fields['prontuario'].queryset = Prontuario.objects.filter(status='arquivo')
        self.fields['setor_destino'].queryset = Setor.objects.exclude(nome__iexact='SAME')

        if setor_origem_padrao:
            self.instance.setor_origem = setor_origem_padrao
