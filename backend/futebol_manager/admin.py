from django.contrib import admin
from .models import *

# Register your models here.
admin.site.register(Time)
admin.site.register(Campeonato)
admin.site.register(Rodada)
admin.site.register(Pais)
admin.site.register(Continente)

@admin.register(EdicaoCampeonato)
class TimesNaEdicao(admin.ModelAdmin):
    filter_horizontal = ['times']

@admin.register(Partida)
class PartidaAdmin(admin.ModelAdmin):
    search_fields = ('Mandante__Nome', 'Visitante__Nome', 'Rodada__nome', 'Rodada__edicao_campeonato__edicao')