from datetime import timedelta
from collections import defaultdict

from django.contrib.admin.views.decorators import staff_member_required
from django.views.decorators.http import require_POST
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.core.paginator import Paginator
from django.db.models import Count, Q, Max, Sum
from django.core.files.storage import FileSystemStorage
from django.db import transaction

from palpites.utils import ranking, rankingUsuariosNoTime, palpite_da_partida, cravadas, processar_medalhas_rodada, recalcular_pontuacao_rodada
from .utils import classificacao, get_anterior_proximo_partida

from .models import Partida, Continente, TipoTime, Time, EdicaoCampeonato, Rodada, Campeonato, Pais, EscopoCampeonato
from usuarios.models import User
from palpites.models import Palpite_Partida, Palpite_Campeonato, Medal, MedalhaRodada, PontuacaoRodada

MIN_JOGOS_MEDIA_MATA_MATA = 4

def verPartida(request: HttpRequest, id: int, contexto: str = "geral", alvo_slug: str | None = None) -> HttpResponse:
    partida = get_object_or_404(
        Partida.objects.select_related("Mandante", "Visitante", "Rodada__edicao_campeonato__campeonato"),
        pk=id,
    )

    anterior, proximo = get_anterior_proximo_partida(partida, contexto, alvo_slug)
    palpites, tam_palpites = palpite_da_partida(partida)

    return render(
        request,
        "palpites/partida.html",
        {
            "title": partida,
            "partida": partida,
            "palpites": palpites,
            "anterior": anterior,
            "proxima": proximo,
            "tamanho_palpites": tam_palpites,
            "contexto": contexto,
            "alvo_slug": alvo_slug,
            "jogoComecou": timezone.now() >= partida.dia,
        },
    )

def verTimes(request : HttpRequest) -> HttpResponse:
    # 1. A busca eficiente ao banco de dados continua a mesma
    continentes_qs = Continente.objects.prefetch_related('paises__times').order_by('nome')
    
    # 2. Aqui começa a transformação dos dados
    dados_para_template = []
    for continente in continentes_qs:
        selecoes_do_continente = []
        clubes_por_pais = {} # Usaremos um dicionário para agrupar os clubes por país

        for pais in continente.paises.all():
            for time in pais.times.all().order_by('slug'):
                if time.tipo == TipoTime.SELECAO:
                    selecoes_do_continente.append(time)
                else: # Se não for seleção, é clube
                    # Se for a primeira vez que vemos este país com um clube, criamos a entrada
                    if pais not in clubes_por_pais:
                        clubes_por_pais[pais] = []
                    clubes_por_pais[pais].append(time)
        
        # Apenas adicionamos o continente à lista final se ele tiver alguma seleção OU algum clube
        if selecoes_do_continente or clubes_por_pais:
            dados_para_template.append({
                'continente_obj': continente,
                'selecoes': sorted(selecoes_do_continente, key=lambda t: t.Nome), # Ordena as seleções alfabeticamente
                'paises_com_clubes': sorted(clubes_por_pais.items(), key=lambda item: item[0].nome) # Ordena os países alfabeticamente
            })

    context = {
        'title': 'Times',
        'dados_para_template': dados_para_template
    }
    
    return render(request, 'futebol_manager/times.html', context)

def verTime(request: HttpRequest, slug: str) -> HttpResponse:
    time = get_object_or_404(Time, slug=slug)
    fas = list(
        User.objects.filter(favorite_team=time).only("id", "username", "profile_image")
    )

    # Traz todas as chaves estrangeiras usadas na view e no template em uma única query SQL
    jogos_qs = (
        Partida.objects
        .filter(Q(Mandante=time) | Q(Visitante=time))
        .select_related(
            "Mandante",
            "Visitante",
            "Rodada",
            "Rodada__edicao_campeonato",
            "Rodada__edicao_campeonato__campeonato",
        )
        .order_by("Rodada__edicao_campeonato", "Rodada__num", "dia", "id")
    )

    jogos_lista = list(jogos_qs)
    partidas_por_edicao_campeonato = defaultdict(list)

    for jogo in jogos_lista:
        if jogo.Rodada and jogo.Rodada.edicao_campeonato:
            partidas_por_edicao_campeonato[jogo.Rodada.edicao_campeonato].append(jogo)

    tem_jogo = bool(jogos_lista)
    tem_acerto = any(jogo.golsMandante != -1 for jogo in jogos_lista)

    # Só calcula o ranking se realmente houver jogo finalizado (evita trabalho à toa)
    acertos = None
    if tem_acerto:
        ids_jogos = [jogo.id for jogo in jogos_lista]
        if Palpite_Partida.objects.filter(partida_id__in=ids_jogos).exists():
            acertos = rankingUsuariosNoTime(jogos_qs)

    return render(request, "futebol_manager/time.html", {
        "title": time.Nome,
        "time": time,
        "fas": fas,
        "temJogo": tem_jogo,
        "temAcerto": tem_acerto,
        "jogos": dict(partidas_por_edicao_campeonato),
        "acertos": acertos,
    })

def verCampeonatos(request : HttpRequest) -> HttpResponse:
    edicoes = EdicaoCampeonato.objects.all()
    edicoes_por_campeonato = defaultdict(list)
    for edicao in edicoes:
        edicoes_por_campeonato[edicao.campeonato].append(edicao)

    edicoes_por_campeonato = dict(edicoes_por_campeonato)
    return render(request, "futebol_manager/campeonatos.html", {
        'title': 'Campeonatos',
        'campeonatos': edicoes_por_campeonato    
    })

def verCampeonato(request: HttpRequest, campeonato_slug: str) -> HttpResponse:
    campeonato = get_object_or_404(Campeonato, slug=campeonato_slug)
    edicoes = (
        EdicaoCampeonato.objects
        .filter(campeonato=campeonato)
        .order_by("-num_edicao", "-edicao")
    )

    # 1. Quadro de medalhas de edições (Ouro > Prata > Bronze)
    ranking_medalhas = list(
        Medal.objects
        .filter(edicao_campeonato__campeonato=campeonato)
        .values("usuario_id", "usuario__username", "usuario__profile_image")
        .annotate(
            ouro=Count("id", filter=Q(nivel=1)),
            prata=Count("id", filter=Q(nivel=2)),
            bronze=Count("id", filter=Q(nivel=3)),
            total=Count("id"),
        )
        .order_by("-ouro", "-prata", "-bronze", "usuario__username")
    )

    # 2. Estatísticas gerais acumuladas (uma única query em PontuacaoRodada)
    stats_agregadas = list(
        PontuacaoRodada.objects
        .filter(
            rodada__edicao_campeonato__campeonato=campeonato,
            rodada__terminou=True,
        )
        .values("usuario_id", "usuario__username")
        .annotate(
            total_pontos=Sum("pontos"),
            total_dif_gols=Sum("dif_gols"),
            total_cravadas=Sum("cravadas"),
            total_zeradas=Sum("zeradas"),
            total_jogos=Sum("jogos_palpitados"),
        )
    )

    for item in stats_agregadas:
        jogos = item["total_jogos"] or 0
        item["media_pontos"] = (item["total_pontos"] / jogos) if jogos > 0 else 0.0

    # Ordenações em memória (poucos usuários — custo irrisório)
    ranking_geral_pontos = sorted(
        stats_agregadas,
        key=lambda x: (-x["total_pontos"], x["total_dif_gols"], -x["total_cravadas"], x["usuario__username"]),
    )
    ranking_cravadas = sorted(
        stats_agregadas,
        key=lambda x: (-x["total_cravadas"], x["total_zeradas"], -x["total_pontos"], x["usuario__username"]),
    )
    ranking_media_pontos = sorted(
        [x for x in stats_agregadas if x["total_jogos"] > 0],
        key=lambda x: (-x["media_pontos"], -x["total_jogos"], x["usuario__username"]),
    )

    # 3. Medalhas de rodadas acumuladas no campeonato
    ranking_medalhas_rodada = list(
        MedalhaRodada.objects
        .filter(rodada__edicao_campeonato__campeonato=campeonato)
        .values("usuario_id", "usuario__username")
        .annotate(
            ouro=Count("id", filter=Q(nivel=MedalhaRodada.OURO)),
            prata=Count("id", filter=Q(nivel=MedalhaRodada.PRATA)),
            bronze=Count("id", filter=Q(nivel=MedalhaRodada.BRONZE)),
            total=Count("id"),
        )
        .order_by("-ouro", "-prata", "-bronze", "usuario__username")
    )

    # 4. Palpites mais comuns (com %)
    palpites_qs = Palpite_Partida.objects.filter(
        partida__Rodada__edicao_campeonato__campeonato=campeonato
    )
    total_palpites = palpites_qs.count()
    palpites_comuns = list(
        palpites_qs
        .values("golsMandante", "golsVisitante")
        .annotate(total=Count("id"))
        .order_by("-total")
    )
    for item in palpites_comuns:
        item["percentual"] = (item["total"] / total_palpites * 100) if total_palpites else 0.0

    # 5. Resultados reais mais comuns (com %)
    partidas_finalizadas_qs = (
        Partida.objects
        .filter(Rodada__edicao_campeonato__campeonato=campeonato)
        .exclude(golsMandante=-1)
        .exclude(golsVisitante=-1)
    )
    total_partidas = partidas_finalizadas_qs.count()
    resultados_comuns = list(
        partidas_finalizadas_qs
        .values("golsMandante", "golsVisitante")
        .annotate(total=Count("id"))
        .order_by("-total")
    )
    for item in resultados_comuns:
        item["percentual"] = (item["total"] / total_partidas * 100) if total_partidas else 0.0

    # 6. Melhores rodadas históricas
    base_rodadas = (
        PontuacaoRodada.objects
        .filter(
            rodada__edicao_campeonato__campeonato=campeonato,
            rodada__terminou=True,
            jogos_palpitados__gt=0,
        )
        .select_related("usuario", "rodada", "rodada__edicao_campeonato")
    )

    melhores_rodadas_pontos = list(
        base_rodadas.order_by("-pontos", "dif_gols", "-cravadas")[:20]
    )

    melhores_rodadas_media = []
    if not campeonato.pontosCorridos:
        melhores_rodadas_media = list(
            base_rodadas
            .filter(jogos_palpitados__gte=MIN_JOGOS_MEDIA_MATA_MATA)
            .order_by("-media_pontos", "-jogos_palpitados", "dif_gols")[:20]
        )
        if not melhores_rodadas_media:
            melhores_rodadas_media = list(
                base_rodadas.order_by("-media_pontos", "-jogos_palpitados", "dif_gols")[:20]
            )

    return render(request, "futebol_manager/campeonato.html", {
        "title": campeonato.nome,
        "campeonato": campeonato,
        "edicoes": edicoes,
        "ranking_medalhas": ranking_medalhas,
        "ranking_geral_pontos": ranking_geral_pontos,
        "ranking_cravadas": ranking_cravadas,
        "ranking_media_pontos": ranking_media_pontos,
        "ranking_medalhas_rodada": ranking_medalhas_rodada,
        "palpites_comuns": palpites_comuns,
        "resultados_comuns": resultados_comuns,
        "melhores_rodadas_pontos": melhores_rodadas_pontos,
        "melhores_rodadas_media": melhores_rodadas_media,
        "min_jogos_media": MIN_JOGOS_MEDIA_MATA_MATA,
    })

def verEdicaoCampeonato(request : HttpRequest, campeonato_slug : str, edicao_slug : str) -> HttpResponse:
    edicao = EdicaoCampeonato.objects.get(campeonato__slug=campeonato_slug, slug=edicao_slug)
    edicoes = EdicaoCampeonato.objects.filter(campeonato=edicao.campeonato)
    cravadasJogadores = cravadas(edicao.id,None)

    rankingJogadores = None
    if edicao.comecou:
        rankingJogadores = ranking(edicao.id,0,0)
        if rankingJogadores is not None:
            rankingJogadores = list(rankingJogadores)

    campeao = None
    if edicao.terminou:
        top_pontuacao = [(id, pontosP) for _, _, id, pontosP, _ in list(rankingJogadores)[:3]]
        campeao = [{'id': usuario[0],'imagem': User.objects.get(id=usuario[0]).profile_image, 'pontos': usuario[1]} for usuario in top_pontuacao]
    
    if edicao.campeonato.pontosCorridos:
        paginator = Paginator(Partida.objects.filter(Rodada__edicao_campeonato=edicao).order_by('Rodada'), 10)
        primeiro_jogo_nao_ocorrido = Partida.objects.filter(Rodada__edicao_campeonato=edicao).order_by('Rodada').first()
    else:
        paginator = Paginator(Partida.objects.filter(Rodada__edicao_campeonato=edicao).order_by('dia'), 10)
        primeiro_jogo_nao_ocorrido = Partida.objects.filter(Rodada__edicao_campeonato=edicao).order_by('dia').first()
        
    if primeiro_jogo_nao_ocorrido:
        jogos_antes = Partida.objects.filter(Rodada__edicao_campeonato=edicao, dia__lt=primeiro_jogo_nao_ocorrido.dia).count()
        pagina_atual = jogos_antes // 10 + 1
    else:
        pagina_atual = paginator.num_pages
        
    page = paginator.get_page(pagina_atual)

    rodadas = list(Rodada.objects.filter(edicao_campeonato=edicao).order_by('num'))   

    contexto = {
        'edicao': edicao,
        "rodadas": rodadas,
        'campeao': campeao,
        'ranking': rankingJogadores,
        "page": page,
        "edicoes": edicoes,
        "cravadas": cravadasJogadores,
        "primeira_rodada": rodadas[0],
        "ultima_rodada": rodadas[-1]
    }

    if edicao.campeonato.pontosCorridos:
        ordem = list(range(1, 21))
        temPalpite = False
        classificacaoCampeonato = classificacao(edicao,1,38,0)
        classificacaoCampeonato = zip(ordem,classificacaoCampeonato)
        if len(Palpite_Campeonato.objects.filter(edicao_campeonato=edicao)) > 0:
            temPalpite = True
        contexto['temPalpite'] = temPalpite
        contexto['ordem'] = ordem
        contexto['classificacao'] = classificacaoCampeonato

    return render(request, "futebol_manager/campeonato_edicao.html", contexto)

def verRodada(
    request: HttpRequest,
    campeonato_slug: str,
    edicao_slug: str,
    rodada: int,
) -> HttpResponse:
    edicao = get_object_or_404(
        EdicaoCampeonato.objects.select_related("campeonato"),
        slug=edicao_slug,
        campeonato__slug=campeonato_slug,
    )
    rodada_obj = get_object_or_404(Rodada, edicao_campeonato=edicao, num=rodada)

    anterior = (
        Rodada.objects
        .filter(edicao_campeonato=edicao, num__lt=rodada_obj.num)
        .order_by("-num")
        .first()
    )
    proxima = (
        Rodada.objects
        .filter(edicao_campeonato=edicao, num__gt=rodada_obj.num)
        .order_by("num")
        .first()
    )

    partidas = list(
        Partida.objects
        .filter(Rodada=rodada_obj)
        .select_related("Mandante", "Visitante")
        .order_by("dia", "id")
    )

    # Estatísticas dos resultados (somente partidas com placar lançado)
    finalizadas = [p for p in partidas if p.golsMandante != -1 and p.golsVisitante != -1]
    qtd_finalizadas = len(finalizadas)
    vitorias_mandante = sum(1 for p in finalizadas if p.golsMandante > p.golsVisitante)
    empates = sum(1 for p in finalizadas if p.golsMandante == p.golsVisitante)
    vitorias_visitante = sum(1 for p in finalizadas if p.golsVisitante > p.golsMandante)
    total_gols = sum(p.golsMandante + p.golsVisitante for p in finalizadas)

    stats_rodada = {
        "total_jogos": len(partidas),
        "finalizadas": qtd_finalizadas,
        "mandante": vitorias_mandante,
        "empates": empates,
        "visitante": vitorias_visitante,
        "pct_mandante": round((vitorias_mandante / qtd_finalizadas) * 100, 1) if qtd_finalizadas else 0,
        "pct_empates": round((empates / qtd_finalizadas) * 100, 1) if qtd_finalizadas else 0,
        "pct_visitante": round((vitorias_visitante / qtd_finalizadas) * 100, 1) if qtd_finalizadas else 0,
        "total_gols": total_gols,
        "media_gols": round(total_gols / qtd_finalizadas, 2) if qtd_finalizadas else 0,
    }

    # Medalhistas da rodada (agrupados por nível para suportar empates)
    medalhas_qs = (
        MedalhaRodada.objects
        .filter(rodada=rodada_obj)
        .select_related("usuario")
        .order_by("usuario__username")
    )
    podio = {
        "ouro": [m.usuario for m in medalhas_qs if m.nivel == MedalhaRodada.OURO],
        "prata": [m.usuario for m in medalhas_qs if m.nivel == MedalhaRodada.PRATA],
        "bronze": [m.usuario for m in medalhas_qs if m.nivel == MedalhaRodada.BRONZE],
    }
    tem_podio = any(podio.values())

    # Ranking da rodada: usa a tabela auxiliar se finalizada; caso contrário usa sua função atual
    if rodada_obj.terminou:
        ranking_rodada = list(
            PontuacaoRodada.objects
            .filter(rodada=rodada_obj)
            .select_related("usuario")
            .order_by("-pontos", "dif_gols", "-cravadas", "usuario__username")
        )
    else:
        ranking_rodada = None  # ou chame sua função atual de ranking para rodada em andamento

    return render(request, "futebol_manager/rodada.html", {
        "rodada": rodada_obj,
        "edicao": edicao,
        "anterior": anterior,
        "proxima": proxima,
        "partidas": partidas,
        "stats_rodada": stats_rodada,
        "podio": podio,
        "tem_podio": tem_podio,
        "ranking_rodada": ranking_rodada,
    })

# Views de Administração
def register_team(request: HttpRequest) -> HttpResponse:
    message = ""
    if request.method == "POST":
        nome = request.POST.get("time")
        tipo_time = request.POST.get("tipo_time", TipoTime.CLUBE)
        pais_obj = None

        # 1. Processamento do Escudo (Upload de Arquivo)
        escudo_file = request.FILES.get("escudo")
        escudo_path = ""
        if escudo_file:
            fs = FileSystemStorage(location='media/Escudos/')
            filename = fs.save(escudo_file.name, escudo_file)
            escudo_path = 'media/Escudos/' + filename

        # 2. Lógica para criação de País caso seja Seleção
        if tipo_time == TipoTime.SELECAO:
            nome_pais = request.POST.get("nome_pais")
            continente_id = request.POST.get("continente")
            bandeira_file = request.FILES.get("bandeira")

            if nome_pais and continente_id:
                continente_obj = Continente.objects.get(id=continente_id)
                bandeira_path = ""
                
                # Upload da Bandeira (Opcional)
                if bandeira_file:
                    fs_bandeira = FileSystemStorage(location='media/Bandeiras/')
                    filename_bandeira = fs_bandeira.save(bandeira_file.name, bandeira_file)
                    bandeira_path = 'media/Bandeiras/' + filename_bandeira

                # get_or_create impede que o código quebre se o usuário tentar 
                # registrar uma seleção de um país que já foi criado antes
                pais_obj, created = Pais.objects.get_or_create(
                    nome=nome_pais,
                    defaults={
                        'continente': continente_obj,
                        'bandeira': bandeira_path
                    }
                )

        # 3. Criação do Time
        aux = Time(
            Nome=nome,
            escudo=escudo_path,
            tipo=tipo_time,
            pais=pais_obj
        )
        aux.save()
        message = f'{nome} registrado com sucesso!'

    edicoes_ativas = EdicaoCampeonato.objects.filter(terminou=False).prefetch_related('campeonato', 'times')
    edicoes_data = []

    for edicao in edicoes_ativas:
        campeonato = edicao.campeonato
        filtros = Q()
        
        # Filtro de Tipo de Time
        if campeonato.tipo_time_aceito != TipoTime.AMBOS:
            filtros &= Q(tipo=campeonato.tipo_time_aceito)
        
        # Filtros Geográficos
        if campeonato.escopo == EscopoCampeonato.NACIONAL:
            filtros &= Q(pais=campeonato.pais)
        elif campeonato.escopo == EscopoCampeonato.CONTINENTAL:
            filtros &= Q(pais__continente=campeonato.continente)
            
        # Busca os times elegíveis e os times que já estão cadastrados na edição
        times_elegiveis = Time.objects.filter(filtros).order_by('Nome')
        times_cadastrados = edicao.times.all()
        
        edicoes_data.append({
            'edicao': edicao,
            'times_elegiveis': times_elegiveis,
            'times_cadastrados': times_cadastrados
        })

    return render(request, "futebol_manager/register_team.html", {
        "title": "Registrar Time",
        "message": message,
        "edicoes": EdicaoCampeonato.objects.filter(terminou=False),
        "times": Time.objects.all().order_by('Nome'),
        "continentes": Continente.objects.all(),
        "edicoes_data": edicoes_data,
    })

def register_tournament(request: HttpRequest) -> HttpResponse:
    message = ""
    if request.method == "POST":
        nome_campeonato = request.POST.get("campeonato")
        edicao_nome = request.POST.get("edicao")
        pontosCorridos = request.POST.get("pontosCorridos") == "on"
        
        # Coleta os novos campos
        tipo_time = request.POST.get("tipo_time_aceito", TipoTime.CLUBE)
        escopo = request.POST.get("escopo", EscopoCampeonato.NACIONAL)
        
        pais_id = request.POST.get("pais")
        continente_id = request.POST.get("continente")
        
        # Busca instâncias apenas se um ID foi fornecido
        pais_obj = Pais.objects.get(id=pais_id) if pais_id else None
        continente_obj = Continente.objects.get(id=continente_id) if continente_id else None

        # get_or_create usando defaults para os novos campos
        # Assim, se o campeonato for novo, ele insere tudo. Se já existir, ele usa o que está no banco.
        campeonato, created = Campeonato.objects.get_or_create(
            nome=nome_campeonato,
            defaults={
                'pontosCorridos': pontosCorridos,
                'tipo_time_aceito': tipo_time,
                'escopo': escopo,
                'pais': pais_obj,
                'continente': continente_obj
            }
        )

        maiorNum = EdicaoCampeonato.objects.filter(campeonato=campeonato).aggregate(Max('num_edicao'))['num_edicao__max']
        if maiorNum is None:
            maiorNum = 0
            
        edicao, edicao_created = EdicaoCampeonato.objects.get_or_create(
            campeonato=campeonato,
            edicao=edicao_nome,
            defaults={'num_edicao': maiorNum + 1}
        )
        
        message = f"{campeonato.nome} - {edicao.edicao} registrado com sucesso!"

    # Passamos continentes e países para popular os selects no HTML
    return render(request, "futebol_manager/register_tournament.html", {
        "message": message,
        "title": "Registrar Torneio",
        "continentes": Continente.objects.all().order_by('nome'),
        "paises": Pais.objects.all().order_by('nome'),
    })

@require_POST
def register_team_tournament(request : HttpRequest) -> HttpResponse:
    times = request.POST.getlist('times')
    for time in times:
        quebra = time.split('_')
        campeonato = Campeonato.objects.get(id=quebra[0])
        edicao = EdicaoCampeonato.objects.get(campeonato=campeonato,id=quebra[1])
        auxTime = Time.objects.get(id=quebra[2])
        edicao.times.add(auxTime)
    return redirect(reverse("register_team"))

def register_match(request : HttpRequest) -> HttpResponse:
    message = ""
    if request.method == "POST":
        mandante = int(request.POST["mandante"])
        visitante = int(request.POST["visitante"])

        if mandante == visitante:
            message = "<h3>Não tem como um time jogar contra ele mesmo</h3>"
            return render(request, "futebol_manager/register_match.html", {
                        "message": message,
                        "title": "Registrar Partida",
                        "campeonatos": EdicaoCampeonato.objects.filter(terminou=False),
            })
        
        rodada = request.POST["rodada"]

        if rodada != "0":
            rodada = Rodada.objects.get(id=rodada)
            lista_partidas = Partida.objects.filter(Rodada=rodada)

            for partida in lista_partidas:
                if mandante == partida.Mandante.id or mandante == partida.Visitante.id or visitante == partida.Mandante.id or visitante == partida.Visitante.id:
                    message = "<h3>Não tem como um time fazer dois jogos na mesma rodada</h3>"
                    return render(request, "futebol_manager/register_match.html", {
                            "message": message,
                            "title": "Registrar Partida",
                            "campeonatos": EdicaoCampeonato.objects.filter(terminou=False),
                    })
        else:
            campeonato = int(request.POST["campeonato"])
            rodada = Rodada(num=request.POST["numRodada"],nome=request.POST["nomeRodada"],edicao_campeonato_id=campeonato)
            rodada.save()

        date = request.POST["date"]
        aux = Partida(dia=date,Rodada=rodada,Mandante=Time.objects.get(id=mandante),Visitante=Time.objects.get(id=visitante))
        aux.save()
        message = "<h3>Jogo Salvo com Sucesso</h3>"
    return render(request, "futebol_manager/register_match.html", {
                "message": message,
                "title": "Registrar Partida",
                "campeonatos": EdicaoCampeonato.objects.filter(terminou=False),
    })

def editarPartida(request : HttpRequest) -> HttpResponse:
    return render(request, "futebol_manager/partida_editar.html", {
                "title": "Registrar Partida",
                "partidas": Partida.objects.filter(dia__gt=(timezone.now() - timedelta(days=3))).order_by('dia'),
                "times": Time.objects.all(),
    })

def register_matches(request : HttpRequest) -> HttpResponse:
    return render(request, "futebol_manager/register_json.html", {})

def finalizarCampeonato(request: HttpRequest, edicao:int) -> HttpRequest:
    campeonato = EdicaoCampeonato.objects.get(id=edicao)
    
    rodadas = Rodada.objects.filter(edicao_campeonato=campeonato, terminou=False)
    for rodada in rodadas:
        rodada.terminou = True
        rodada.save()
        processar_medalhas_rodada(rodada)

    rankingJogadores = ranking(edicao,0,0)
    if rankingJogadores is not None:
        rankingJogadores = list(rankingJogadores)

    top_pontuacao = [(id, pontosP) for _, _, id, pontosP, _ in list(rankingJogadores)[:3]]
    
    Medal.objects.filter(edicao_campeonato=campeonato).delete()
    for i, jogador in enumerate(top_pontuacao,1):
        aux = Medal(usuario = User.objects.get(id=jogador[0]), edicao_campeonato = campeonato, nivel = i)
        aux.save()
    
    campeonato.terminou = True
    campeonato.save()
    
    url = reverse('edicao', args=(campeonato.campeonato.id,campeonato.num_edicao,))
    return redirect(url)

@staff_member_required
@require_POST
def finalizar_rodada(request, rodada_id: int):
    rodada = get_object_or_404(
        Rodada.objects.select_related("edicao_campeonato__campeonato"),
        id=rodada_id,
    )

    with transaction.atomic():
        rodada.terminou = True
        rodada.save(update_fields=["terminou"])
        recalcular_pontuacao_rodada(rodada)
        processar_medalhas_rodada(rodada)

    return redirect(reverse("rodada", kwargs={
        "campeonato_slug": rodada.edicao_campeonato.campeonato.slug,
        "edicao_slug": rodada.edicao_campeonato.slug,
        "rodada": rodada.num,
    }))