// Junta modelo, cálculos e tabelas em index.html, e o mesmo painel com mercado inventado em demo.html. Uso: node montar.js
const fs = require('fs'), path = require('path'), l = f => fs.readFileSync(path.join(__dirname, f), 'utf8').replace(/\r\n/g, '\n');
function troca(s, a, b) { if (s.split(a).length !== 2) throw Error('trecho não encontrado, ' + a.slice(0, 40)); return s.replace(a, () => b); }
function monta() {
  const index = troca(troca(l('modelo.html'), '/*TABELAS*/', l('tabelas.json').trim()), '/*CALC*/', l('calc.js')); let d = index;
  d = troca(d, '<script src="dados/ultima.js"></script><script src="leituras.js"></script>', '<script>\n' + l('demo.js') + '</script>');
  d = troca(d, 'OBS=Date.UTC(2026,11,26),', 'OBS=Date.UTC(2026,9,21),'); d = troca(d, 'LANC=Date.UTC(2026,11,24),', 'LANC=Date.UTC(2026,9,21),');
  d = troca(d, "setInterval(()=>['dados/ultima.js','leituras.js'].forEach(u=>{const s=document.createElement('script');s.src=u+'?'+Date.now();s.onload=s.onerror=()=>s.remove();document.head.append(s)}),3e5);", '');
  d = troca(d, '</head><body><main>', '</head><body><main><p class="b"><b>Demonstração com dados inventados.</b> Preços, ETFs, dominância, on-chain, resultados e leitura são fictícios. As estatísticas de testes e de ciclos passados são as reais do painel.</p>');
  return { 'index.html': index, 'demo.html': troca(d, '<title>Painel do BTC</title>', '<title>Demonstração do painel</title>') };
}
if (require.main === module) { for (const [f, s] of Object.entries(monta())) fs.writeFileSync(path.join(__dirname, f), s); console.log('index.html e demo.html prontos'); }
module.exports = { monta };
