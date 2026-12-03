from django.db.models import Q
from django.shortcuts import get_object_or_404

from ..models import Partida, Time, EdicaoCampeonato

def get_anterior_proximo_partida(partida: Partida, contexto: str = "geral", alvo_slug: str | None = None) -> tuple[Partida | None, Partida | None]:
    qs = Partida.objects.order_by("dia", "id")

    if contexto == "time" and alvo_slug:
        time = get_object_or_404(Time, slug=alvo_slug)
        qs = qs.filter(Q(Mandante=time) | Q(Visitante=time))
    elif contexto == "edicao" and alvo_slug:
        edicao = get_object_or_404(EdicaoCampeonato, slug=alvo_slug)
        qs = qs.filter(Rodada__edicao_campeonato=edicao)

    partidas = list(qs)

    try:
        indice = partidas.index(partida)
    except ValueError:
        return None, None

    anterior = partidas[indice - 1] if indice > 0 else None
    proximo = partidas[indice + 1] if indice + 1 < len(partidas) else None
    return anterior, proximo

def definirVencedor(golsMandante, golsVisitante):
    if golsMandante > golsVisitante:
        return 1
    elif golsMandante < golsVisitante:
        return 2
    return 0