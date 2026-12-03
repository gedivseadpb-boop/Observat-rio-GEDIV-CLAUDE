// Abre o site montado (pasta dist) num navegador sem interface e confere que carrega os dados sem erro.
const http = require('http'), fs = require('fs'), path = require('path');
const { chromium } = require('playwright');
const raiz = path.resolve(process.argv[2] || 'dist');
const tipos = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json', '.png': 'image/png' };
const servidor = http.createServer((req, res) => {
  const alvo = path.join(raiz, decodeURIComponent(req.url.split('?')[0]).replace(/\/$/, '/index.html'));
  if (!alvo.startsWith(raiz) || !fs.existsSync(alvo)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'content-type': tipos[path.extname(alvo)] || 'application/octet-stream' }); res.end(fs.readFileSync(alvo));
});
(async () => {
  await new Promise(r => servidor.listen(0, r));
  const base = `http://127.0.0.1:${servidor.address().port}/`;
  const navegador = await chromium.launch(process.env.CHROMIUM_PATH ? { executablePath: process.env.CHROMIUM_PATH, args: ['--no-sandbox'] } : {});
  const pagina = await navegador.newPage();
  const erros = [];
  pagina.on('pageerror', e => erros.push(String(e)));
  pagina.on('console', m => { if (m.type() === 'error') erros.push(m.text()); });
  await pagina.goto(base, { waitUntil: 'networkidle' });
  const texto = await pagina.evaluate(() => document.body.innerText);
  const dados = JSON.parse(fs.readFileSync(path.join(raiz, 'dados.json'), 'utf8'));
  const cob = await pagina.goto(base + 'cobertura.html');
  const resultado = { status_cobertura: cob.status(), tem_painel: /Painel do Diário Oficial/.test(texto), celulas: dados.celulas.length, erros };
  console.log(JSON.stringify(resultado));
  await navegador.close(); servidor.close();
  if (erros.length || cob.status() !== 200 || !resultado.tem_painel) process.exit(1);
})();
