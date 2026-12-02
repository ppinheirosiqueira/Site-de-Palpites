document.addEventListener('DOMContentLoaded', function() {
    if (temPalpite){
        pegar_palpite(edicaoId,idGrupo)
    }
})

function pegar_palpite(idCampeonato,idGrupo = null){
    var url
    if (idGrupo != null){
        url = '../pegarPalpite/' + idCampeonato + '/' + idGrupo
    }
    else{
        url = '../../pegarPalpite/' + idCampeonato
    }
    fetch(url)
    .then(function(response) {
        return response.json()
    })
    .then(function(data) {
        tabela = document.getElementsByClassName('palpites')[0]
        texto = `<thead><tr class="header"><th class="posicao">Posição</th>`
        data.palpites.forEach(user => {
            texto += `<th>${user.nome}</th>`
        })
        texto += `</tr></thead><tbody>`
        quantidadePalpites = data.palpites[0].palpites.length
        for (i=0; i < quantidadePalpites; i++){
            texto += adicionarLinha(i,data.palpites,data.times)
        }
        texto += `</tbody>`
        tabela.innerHTML = texto
    })
    .catch(function(error) {
        console.log('Ocorreu um erro:', error)
    })
}

function adicionarLinha(posicao, palpites,times) {
    var row = "<tr><td class='posicao'>" + (posicao + 1) + "</td>"
    palpites.forEach(palpite => {
        time = times[palpite.palpites[posicao].time]
        row += `<td><img class="escudo" src="../../${time.escudo}" alt="escudo ${time.Nome}" title="${time.Nome}"></td>`
    })
    row += "</tr>"
    return row
}