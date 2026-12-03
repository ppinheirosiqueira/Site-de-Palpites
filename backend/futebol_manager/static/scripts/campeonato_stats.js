document.addEventListener('DOMContentLoaded', () => {
    const botoes = document.querySelectorAll('.btn-metrica');
    if (botoes.length === 0) return;

    botoes.forEach(btn => {
        btn.addEventListener('click', () => {
            botoes.forEach(b => b.classList.remove('ativo'));
            btn.classList.add('ativo');

            const alvoId = btn.dataset.alvo;
            document.querySelectorAll('#ranking-media, #ranking-pontos').forEach(tabela => {
                tabela.style.display = tabela.id === alvoId ? '' : 'none';
            });
        });
    });
});