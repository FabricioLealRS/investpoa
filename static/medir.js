/* Conta o que é consultado no mapa (bairro, atividade, setor), sem identificar ninguém: só um contador por dia no servidor. */
window.medir = function (tipo, valor) {
  try {
    if (!valor) return;
    var corpo = JSON.stringify({ t: tipo, v: String(valor) });
    if (navigator.sendBeacon) navigator.sendBeacon('/api/evento', new Blob([corpo], { type: 'text/plain' }));
    else fetch('/api/evento', { method: 'POST', body: corpo, keepalive: true });
  } catch (e) { /* medir nunca atrapalha */ }
};
