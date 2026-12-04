document.addEventListener('DOMContentLoaded', () => {
    const LIMITE_INICIAL = 5;

    function atualizarVisibilidadeBotao(card) {
        const btn = card.querySelector('.btn-expandir');
        if (!btn) return;

        // Considera a tabela atualmente visível dentro do card
        const tabelaVisivel = Array.from(card.querySelectorAll('.tabela-expansivel'))
            .find(t => t.style.display !== 'none');

        const totalLinhas = tabelaVisivel
            ? tabelaVisivel.querySelectorAll('tbody tr').length
            : 0;

        if (totalLinhas <= LIMITE_INICIAL) {
            btn.hidden = true;
            card.classList.remove('expandido');
            btn.setAttribute('aria-expanded', 'false');
        } else {
            btn.hidden = false;
        }
    }

    // Configura todos os cards expansíveis
    document.querySelectorAll('.card-expansivel').forEach(card => {
        const btn = card.querySelector('.btn-expandir');
        if (!btn) return;

        atualizarVisibilidadeBotao(card);

        btn.addEventListener('click', () => {
            const expandido = card.classList.toggle('expandido');
            btn.setAttribute('aria-expanded', String(expandido));
            btn.title = expandido ? 'Mostrar menos' : 'Ver mais';
            btn.setAttribute('aria-label', expandido ? 'Recolher lista' : 'Expandir lista');
        });
    });

    // Alternância do seletor de Estatísticas Gerais
    const seletorStats = document.getElementById('seletorEstatisticasCamp');
    if (seletorStats) {
        const cardGeral = seletorStats.closest('.card-expansivel');
        const tabelasGerais = document.querySelectorAll('.tabela-stat-geral');

        seletorStats.addEventListener('change', () => {
            const alvoId = seletorStats.value;
            tabelasGerais.forEach(tabela => {
                tabela.style.display = tabela.id === alvoId ? '' : 'none';
            });
            if (cardGeral) {
                atualizarVisibilidadeBotao(cardGeral);
            }
        });
    }

    // Alternância de Melhores Rodadas (Média vs Pontuação)
    const botoes = document.querySelectorAll('.btn-metrica');
    if (botoes.length > 0) {
        const tabelasRodadas = document.querySelectorAll('#ranking-media, #ranking-pontos');
        botoes.forEach(btn => {
            btn.addEventListener('click', () => {
                botoes.forEach(b => b.classList.remove('ativo'));
                btn.classList.add('ativo');

                const alvoId = btn.dataset.alvo;
                tabelasRodadas.forEach(tabela => {
                    tabela.style.display = tabela.id === alvoId ? '' : 'none';
                });
            });
        });
    }
});