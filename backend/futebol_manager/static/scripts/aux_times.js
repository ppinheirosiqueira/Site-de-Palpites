
document.addEventListener('DOMContentLoaded', () => {
    const inputBusca = document.getElementById('busca-time');
    const botoes = document.querySelectorAll('.filtro-btn');
    const continentes = document.querySelectorAll('.continente-bloco');
    const semResultados = document.getElementById('sem-resultados');
    let continenteAtivo = 'todos';

    function normalizar(texto) {
        return (texto || '')
            .normalize('NFD')
            .replace(/[\u0300-\u036f]/g, '')
            .toLowerCase()
            .trim();
    }

    function aplicarFiltros() {
        const termo = normalizar(inputBusca.value);
        let totalVisiveis = 0;

        continentes.forEach(bloco => {
            const matchContinente = continenteAtivo === 'todos' || bloco.dataset.continente === continenteAtivo;
            if (!matchContinente) {
                bloco.style.display = 'none';
                return;
            }

            let visiveisNoContinente = 0;

            bloco.querySelectorAll('.subsecao').forEach(subsecao => {
                let visiveisNaSubsecao = 0;

                if (subsecao.dataset.subsecao === 'clubes') {
                    subsecao.querySelectorAll('.pais-bloco').forEach(paisBloco => {
                        let visiveisNoPais = 0;
                        paisBloco.querySelectorAll('.time-card').forEach(card => {
                            const match = !termo ||
                                normalizar(card.dataset.nome).includes(termo) ||
                                normalizar(card.dataset.pais).includes(termo);
                            card.style.display = match ? '' : 'none';
                            if (match) visiveisNoPais++;
                        });
                        paisBloco.style.display = visiveisNoPais > 0 ? '' : 'none';
                        if (termo && visiveisNoPais > 0) paisBloco.open = true;
                        visiveisNaSubsecao += visiveisNoPais;
                    });
                } else {
                    subsecao.querySelectorAll('.time-card').forEach(card => {
                        const match = !termo ||
                            normalizar(card.dataset.nome).includes(termo) ||
                            normalizar(card.dataset.pais).includes(termo);
                        card.style.display = match ? '' : 'none';
                        if (match) visiveisNaSubsecao++;
                    });
                }

                subsecao.style.display = visiveisNaSubsecao > 0 ? '' : 'none';
                visiveisNoContinente += visiveisNaSubsecao;
            });

            bloco.style.display = visiveisNoContinente > 0 ? '' : 'none';
            totalVisiveis += visiveisNoContinente;
        });

        semResultados.style.display = totalVisiveis === 0 ? 'block' : 'none';
    }

    inputBusca.addEventListener('input', aplicarFiltros);

    botoes.forEach(btn => {
        btn.addEventListener('click', () => {
            botoes.forEach(b => b.classList.remove('ativo'));
            btn.classList.add('ativo');
            continenteAtivo = btn.dataset.continente;
            aplicarFiltros();
        });
    });
});