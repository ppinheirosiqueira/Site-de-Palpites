from django.contrib import admin
from .models import *

# Register your models here.
admin.site.register(Palpite_Campeonato)
admin.site.register(Medal)
admin.site.register(MedalhaRodada)

class EdicaoFilter(admin.SimpleListFilter):
    title = 'Edição'
    parameter_name = 'edicao'

    def lookups(self, request, model_admin):
        from futebol_manager.models import EdicaoCampeonato
        return [(e.id, str(e)) for e in EdicaoCampeonato.objects.all()]

    def queryset(self, request, queryset):
        if self.value():
            return queryset.filter(partida__Rodada__edicao_campeonato__id=self.value())
        return queryset

@admin.register(Palpite_Partida)
class PalpitePartidaAdmin(admin.ModelAdmin):
    list_filter = (EdicaoFilter,)
    list_display = ('usuario', 'partida', 'golsMandante', 'golsVisitante')
    raw_id_fields = ('partida',)