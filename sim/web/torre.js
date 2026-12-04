// Panel de la torre (elevador y empujador con motores a pasos). Manda las órdenes PROPUESTAS (HOME, ELEV, EMP, TORQUE)
// por el mismo camino que la Jetson y muestra lo que simula sim/nucleo/torre.py. Se apoya en sim.js ($, ws, mandar, S).
'use strict';
(() => {
  const esc = t => String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;');
  const estilo = document.createElement('style');
  estilo.textContent = '#torreDatos .aviso,#torreDrivers .aviso{color:var(--warn)} #torreDrivers table{border-collapse:collapse}' +
    ' #torreDrivers th,#torreDrivers td{padding:6px 8px;border-bottom:1px solid var(--border);text-align:left;vertical-align:top}' +
    ' #torreDrivers th{font:600 11px var(--sans);color:var(--faint);text-transform:uppercase;letter-spacing:.06em}';
  document.head.appendChild(estilo);
  let ident = 100;
  const enviar = linea => mandar({ accion: 'usb_enviar', texto: linea.replace('{id}', ++ident) });
  const plat = () => S.estado?.torre?.elevador.plataforma_cm ?? 81.85;

  document.querySelectorAll('[data-twr]').forEach(b => b.onclick = () => enviar(b.dataset.twr));
  $('tElevB').onclick = () => enviar(`ELEV {id} ${(+$('tElev').value / 100).toFixed(4)}`);
  $('tEmpB').onclick = () => enviar(`EMP {id} ${(+$('tEmp').value / 100).toFixed(4)}`);
  document.querySelectorAll('[data-elev]').forEach(b => b.onclick = () => {
    const v = +b.dataset.elev, cm = v < 0 ? plat() + v : v;       // "Bajar un nivel" = 7.0 cm desde donde está
    $('tElev').value = cm.toFixed(2); enviar(`ELEV {id} ${(cm / 100).toFixed(4)}`);
  });
  document.querySelectorAll('[data-emp]').forEach(b => b.onclick = () => { $('tEmp').value = b.dataset.emp; enviar(`EMP {id} ${(+b.dataset.emp / 100).toFixed(4)}`); });
  document.querySelectorAll('[data-falla]').forEach(b => b.onclick = () => mandar({ accion: 'falla_torre', cual: b.dataset.falla }));
  $('tFix').oninput = e => { $('tFixV').textContent = e.target.value; mandar({ accion: 'torre', que: 'fixtures', valor: +e.target.value }); };
  $('tVref').oninput = e => { const v = +e.target.value; $('tVrefV').textContent = `${v.toFixed(2)} V → ${(v / 0.8).toFixed(2)} A`; mandar({ accion: 'torre', que: 'vref', valor: v }); };
  $('tPlanB').onchange = e => mandar({ accion: 'torre', que: 'avance', valor: e.target.checked ? 0.008 : 0.002 });

  const antes = ws.onmessage;
  ws.onmessage = ev => { antes(ev); const m = JSON.parse(ev.data); if (m.tipo === 'estado' && m.torre && $('p-manejar').classList.contains('activa')) pintar(m); };

  const poner = (el, html) => { if (el._h !== html) { el._h = html; el.innerHTML = html; } };
  function pintar(e) {
    const t = e.torre, el = t.elevador, fin = new Set([...e.electrico.finales, ...e.electrico.finales_torre]);
    const dato = (titulo, valor, clase = '') => `<div class="dato"><b>${titulo}</b><span class="${clase}">${valor}</span></div>`;
    poner($('torreDatos'),
      dato('Plataforma', `${el.plataforma_cm.toFixed(2)} cm`) +
      dato('Izq. / der.', `${el.izq_cm.toFixed(2)} / ${el.der_cm.toFixed(2)}`) +
      dato('Ladeo', el.trabada ? `${el.ladeo_mm.toFixed(1)} mm · TRABADA` : `${el.ladeo_mm.toFixed(1)} mm`, el.trabada ? 'mal' : Math.abs(el.ladeo_mm) > 1 ? 'aviso' : '') +
      dato('Empujador', `${t.empujador_cm.toFixed(2)} cm`) +
      dato('Finales (1 = presionado)', ['FC1', 'FC2', 'FC3', 'FC4'].map(k => `${k} ${fin.has(k) ? 1 : 0}`).join(' · ')) +
      dato('VL53L0X de la pila', `${t.vl_pila_mm} mm`) +
      dato('Corriente a 12 V', `${t.i_12v.toFixed(2)} A`));
    const filas = t.drivers.map((d, k) => {
      const m = t.motores.find(x => x.driver === d.id), mot = m ? `${esc(m.nombre)}${m.bobinas !== 'ok' ? ' · <span class="mal">' + esc(m.bobinas) + '</span>' : m.sentido < 0 ? ' · <span class="aviso">gira al revés</span>' : ''}` : '<span class="mal">ningún motor conectado</span>';
      const est = m && m.atascado ? '<span class="mal">atascado: pierde pasos</span>' : m && m.fuerza ? (m.rpm ? `${m.rpm.toFixed(0)} rpm` : 'con fuerza') : 'sin fuerza';
      return `<tr><td>A4988 #${d.n}<br><small>${esc(d.nombre)}</small></td><td>${mot}<br><small class="${d.energia ? 'ok' : 'tenue'}">${esc(d.motivo)}</small></td>
        <td>${est}${m && m.perdidos ? `<br><small>${m.perdidos} pasos perdidos</small>` : ''}</td><td>${d.micro ? "1/" + d.micro : "—"} · ${d.i.toFixed(2)} A<br><small class="${d.temp > 120 ? 'mal' : ''}">${d.temp.toFixed(0)} °C</small></td></tr>`;
    }).join('');
    poner($('torreDrivers'), `<table class="tabla" style="width:100%;font-size:13px;margin-top:10px"><thead><tr><th>Driver</th><th>Motor y estado</th><th>Movimiento</th><th>Paso · I · T</th></tr></thead><tbody>${filas}</tbody></table>` +
      (t.avisos.length ? `<p class="mal">${esc(t.avisos[0])}</p>` : ''));
  }
})();
