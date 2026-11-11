/* Painel — modo estático (site público sem servidor).
   Reproduz no navegador a MESMA projeção do perfil público da API (observatorio/painel/indicadores.py),
   a partir de dados.json, que só contém registros conferidos e nenhum dado pessoal.
   A equivalência com a API é verificada por teste automatizado (tests/test_publicacao.py). */
(function (raiz) {
  'use strict';
  const TIPOS_REFEITO = ['RETIFICACAO', 'CORRECAO', 'REPUBLICACAO'], SEM_EFEITO = 'TORNADO_SEM_EFEITO';
  const CARTOES = ['processos', 'resenhas', 'decisoes', 'deferidos', 'indeferidos', 'refeitos', 'sem_efeito'];
  const ROTULOS = { processos: 'Total de processos', resenhas: 'Total de resenhas', decisoes: 'Total de decisões individuais', deferidos: 'Deferidos', indeferidos: 'Indeferidos', refeitos: 'Refeitos', sem_efeito: 'Tornados sem efeito' };
  const lista = v => (v == null || v === '') ? [] : (Array.isArray(v) ? v : String(v).split(',')).filter(Boolean);

  function filtros(bruto, D) {
    const cat = D.catalogo, tem = (arr, v) => arr.some(x => x.codigo === v);
    return {
      escopo: 'conferido', inicio: bruto.inicio || null, fim: bruto.fim || null,
      eixo: tem(cat.eixos, bruto.eixo) ? bruto.eixo : null, modalidade: tem(cat.modalidades, bruto.modalidade) ? bruto.modalidade : null,
      condicao: tem(cat.condicoes, bruto.condicao) ? bruto.condicao : null,
      grupo: lista(bruto.grupo).filter(g => tem(cat.grupos, g) || g === 'NAO_INFORMADO'),
      subcategoria: lista(bruto.subcategoria).filter(s => tem(cat.subcategorias, s)),
      resultado: ['DEFERIDO', 'INDEFERIDO', 'NAO_INFORMADO'].includes(bruto.resultado) ? bruto.resultado : null,
      vinculo: ['EXPRESSO', 'NAO_EXPRESSO'].includes(bruto.vinculo) ? bruto.vinculo : null,
      cartao: CARTOES.includes(bruto.cartao) ? bruto.cartao : null,
      tema: tem(cat.temas_candidatos, bruto.tema) ? bruto.tema : null, busca: null
    };
  }
  function passa(l, f) {
    if (f.tema) { if (l.e !== null || l.t !== f.tema) return false; } else if (l.e === null) return false;
    if (f.eixo && l.e !== f.eixo) return false;
    if (f.modalidade && !(l.e === 'PROGRESSAO' && l.m === f.modalidade)) return false;
    if (f.condicao && !(l.e === 'PROGRESSAO' && (l.c || 'NAO_INFORMADA') === f.condicao)) return false;
    if (f.grupo.length && !(l.e === 'PROGRESSAO' && f.grupo.includes(l.g || 'NAO_INFORMADO'))) return false;
    if (f.subcategoria.length && !(l.e === 'TEMPO_SERVICO' && f.subcategoria.includes(l.s))) return false;
    if (f.resultado && l.res !== f.resultado) return false;
    if (f.vinculo && l.v !== f.vinculo) return false;
    return true;
  }
  const noPeriodo = (d, f) => (!f.inicio && !f.fim) ? true : Boolean(d) && (!f.inicio || d >= f.inicio) && (!f.fim || d <= f.fim);
  const conta = ls => ({ total: ls.length, deferido: ls.filter(l => l.res === 'DEFERIDO').length, indeferido: ls.filter(l => l.res === 'INDEFERIDO').length, nao_informado: ls.filter(l => l.res === 'NAO_INFORMADO').length });

  function painel(D, bruto) {
    const f = filtros(bruto || {}, D), cat = D.catalogo;
    const dim = D.linhas.filter(l => passa(l, f));
    const originais = dim.filter(l => l.nat === 'ORIGINAL' && noPeriodo(l.d, f));
    const atosDim = new Set(dim.filter(l => l.nat === 'ORIGINAL').map(l => l.a));
    const validos = D.eventos.filter(e => atosDim.has(e.a) && noPeriodo(e.d, f));
    const refeitos = new Set(validos.filter(e => TIPOS_REFEITO.includes(e.tipo)).map(e => e.a));
    const semEfeito = new Set(validos.filter(e => e.tipo === SEM_EFEITO).map(e => e.a));
    const indicadores = {
      processos: new Set(originais.filter(l => l.p).map(l => l.p)).size, resenhas: new Set(originais.map(l => l.a)).size, decisoes: originais.length,
      deferidos: originais.filter(l => l.res === 'DEFERIDO').length, indeferidos: originais.filter(l => l.res === 'INDEFERIDO').length,
      refeitos: refeitos.size, sem_efeito: semEfeito.size
    };
    let recorte = originais;
    if (f.cartao === 'processos') recorte = originais.filter(l => l.p);
    else if (f.cartao === 'deferidos' || f.cartao === 'indeferidos') recorte = originais.filter(l => l.res === (f.cartao === 'deferidos' ? 'DEFERIDO' : 'INDEFERIDO'));
    else if (f.cartao === 'refeitos' || f.cartao === 'sem_efeito') { const alvo = f.cartao === 'refeitos' ? refeitos : semEfeito; recorte = dim.filter(l => alvo.has(l.a) && l.nat === 'ORIGINAL'); }
    const prog = recorte.filter(l => l.e === 'PROGRESSAO'), tempo = recorte.filter(l => l.e === 'TEMPO_SERVICO');
    const datas = [...new Set(recorte.map(l => l.d || ''))].sort();
    const nomeGrupo = c => { const g = cat.grupos.find(x => x.codigo === c); return g ? g.nome : 'Grupo não informado'; };
    const series = {
      por_assunto: [
        Object.assign({ chave: 'VERTICAL', rotulo: 'Progressão Vertical' }, conta(prog.filter(l => l.m === 'VERTICAL'))),
        Object.assign({ chave: 'HORIZONTAL', rotulo: 'Progressão Horizontal' }, conta(prog.filter(l => l.m === 'HORIZONTAL'))),
        Object.assign({ chave: 'TEMPO_SERVICO', rotulo: 'Tempo de Serviço' }, conta(tempo))],
      progressao_sem_modalidade: prog.filter(l => l.m === null).length,
      por_data: datas.map(d => { const g = recorte.filter(l => (l.d || '') === d); return { data: d, vertical: g.filter(l => l.m === 'VERTICAL').length, horizontal: g.filter(l => l.m === 'HORIZONTAL').length, tempo: g.filter(l => l.e === 'TEMPO_SERVICO').length, total: g.length }; }),
      por_grupo: cat.grupos.map(g => g.codigo).concat(['NAO_INFORMADO']).map(c => { const ls = prog.filter(l => (l.g || 'NAO_INFORMADO') === c); return ls.length ? Object.assign({ grupo: c, nome: nomeGrupo(c), horizontal: ls.filter(l => l.m === 'HORIZONTAL').length, vertical: ls.filter(l => l.m === 'VERTICAL').length }, conta(ls)) : null; }).filter(Boolean),
      por_subcategoria: cat.subcategorias.map(s => { const ls = tempo.filter(l => l.s === s.codigo); return Object.assign({ codigo: s.codigo, nome: s.nome }, conta(ls), { situacao: ls.length ? null : (D.cobertura.completa ? 'sem ocorrência confirmada no período verificado' : 'cobertura pendente') }); }),
      por_condicao: cat.condicoes.map(c => ({ condicao: c.codigo, nome: c.nome, total: prog.filter(l => (l.c || 'NAO_INFORMADA') === c.codigo).length }))
    };
    const resenhas = new Map();
    recorte.forEach(l => {
      if (!resenhas.has(l.a)) resenhas.set(l.a, { ato_id: 'ato-' + l.a, resenha: l.r, sufixo: l.sx, data: l.d, pagina: l.pg, eixo: l.e, modalidade: l.m, condicao: l.c, grupo: l.g, subcategoria: l.s, tema_candidato: l.t, vinculo: l.v, natureza: l.nat, decisoes: 0, deferido: 0, indeferido: 0, pendencias: [], refeito: refeitos.has(l.a), sem_efeito: semEfeito.has(l.a), url_oficial: l.u, pdf_no_acervo: null });
      const r = resenhas.get(l.a); r.decisoes += 1; r.deferido += l.res === 'DEFERIDO' ? 1 : 0; r.indeferido += l.res === 'INDEFERIDO' ? 1 : 0;
    });
    const temaNome = f.tema ? (cat.temas_candidatos.find(t => t.codigo === f.tema) || {}).nome : null;
    const porTipo = {}; cat.alteracoes.forEach(a => { porTipo[a.codigo] = validos.filter(e => e.tipo === a.codigo).length; });
    const chaveOrdem = r => (r.data || '') + String(r.pagina).padStart(6, '0');
    return {
      meta: { sistema: D.sistema, versao_regras: D.versao_regras, perfil: 'publico', escopo: 'conferido', preliminar: false, tema: f.tema,
        universo: f.tema ? `Tema candidato: ${temaNome} — fora dos dois eixos, aguardando decisão da GEDIV` : 'Dois eixos: Progressão Funcional e Tempo de Serviço/Contribuição',
        rotulo: 'Decisões conferidas', dados_individuais: false, filtros: f, cartao: f.cartao, cobertura: D.cobertura },
      indicadores, ajuda: ROTULOS,
      apoio: Object.assign({}, D.apoio_base, { eventos_de_alteracao: validos.filter(e => TIPOS_REFEITO.includes(e.tipo)).length, eventos_por_tipo: porTipo }),
      series, resenhas: [...resenhas.values()].sort((x, y) => chaveOrdem(x) < chaveOrdem(y) ? 1 : chaveOrdem(x) > chaveOrdem(y) ? -1 : 0), linhas: [],
      eventos: D.eventos.map((e, i) => ({ id: 'evento-' + (i + 1), ato_id: null, tipo: e.tipo, subtipo: e.subtipo, data_publicacao: e.d, pagina: e.pg, modificador: e.mod, estado: 'VALIDADO', ato_original_id: 'ato-' + e.a, ato_sugerido_id: null, vinculo: null, fundamento: null, resenhas_citadas: [], processos_citados: [], texto: null }))
    };
  }
  raiz.PainelEstatico = { painel };
  if (typeof module !== 'undefined' && module.exports) module.exports = { painel };
  if (typeof window !== 'undefined') window.PAINEL_ESTATICO = true;
})(typeof window !== 'undefined' ? window : globalThis);
