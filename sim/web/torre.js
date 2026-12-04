// Pestaña Torre (elevador y empujador con motores a pasos). Manda las órdenes PROPUESTAS (HOME, ELEV, EMP, TORQUE)
// por el mismo camino que la Jetson, dice en palabras qué pasa y qué falta, y dibuja la torre para picar la altura.
// Se apoya en sim.js ($, ws, mandar, S). La física es de sim/nucleo/torre.py; lo que el ESP32 cree llega en la línea TWR.
'use strict';
(() => {
  const H_HOME = 38.35, H_MAX = 82.35, H_CARGA = 81.85, H_BANDA = 82.15, H_FC4 = 83.15, EMP_MAX = 25;
  const esc = t => String(t).replace(/&/g, '&amp;').replace(/</g, '&lt;');
  const FALLAS = {
    sin_home: 'Primero haz Home: sin home el ESP32 no sabe dónde está la plataforma.',
    empujador_fuera: 'El empujador está afuera: guárdalo (0) antes de mover el elevador, o chocaría con la pila.',
    fuera_de_rango: 'Esa posición está fuera del rango (plataforma 38.35 a 82.35 cm; empujador 0 a 25 cm).',
    tope: 'El final de arriba (FC4) está abierto: no subo más.',
    final_elev: 'Un final de abajo se abrió a media bajada (¿cable roto?). Se perdió el home.',
    final_emp: 'El final del empujador se abrió antes de llegar (¿cable roto?). Se perdió el home.',
    elevador_disparejo: 'Un lado llegó a su final y el otro no: los husillos no van parejos o a un driver no le llegan pulsos.',
    home_no_encontrado: 'Recorrió todo y nunca pisó el final: ¿motor sin fuerza, desconectado o final que no entra?',
    final_trabado: 'El final sigue presionado aunque ya se alejó: final pegado o cable roto.',
    paro: 'Se apretó el paro: todo se detuvo y se perdió el home.',
    falla_paro: 'El ESP32 sigue en falla por el paro: pica «Rearmar tras el paro».',
    paro_presionado: 'El paro sigue apretado: suéltalo y vuelve a rearmar.',
    ocupado: 'Todavía se está moviendo: espera o pica STOP.',
    elevador_moviendose: 'El elevador se está moviendo: espera a que termine.',
  };

  // ids altos y al azar: así no se confunden con los de la misión o de un programa, ni con respuestas de antes de recargar
  let ident = 50000 + Math.floor(Math.random() * 40000), pend = null, msg = null, ultimo = null, hover = null;
  const ahora = () => performance.now() / 1000;
  const vel = () => +$('twVel').value;                       // mm/s
  function enviar(linea, p) {
    const id = ++ident;
    mandar({ accion: 'usb_enviar', texto: linea.replace('{id}', id) });
    if (p) pend = { id, t0: ahora(), ...p };
    msg = null; pintarYa();
  }

  // ------------------------------------------------------------------ lo que se puede y lo que no
  function falloParo(e) {                                     // ¿el ESP32 quedó en falla por el paro y falta REARME?
    for (let i = e.monitor.length - 1; i >= 0; i--) {
      const l = e.monitor[i];
      if (l.includes('REARMADO') || l.includes('ESP32 listo')) return false;
      if (/FAULT (paro|falla_paro)/.test(l)) return true;
    }
    return false;
  }
  function bloqueo(e) {                                       // razón por la que no se puede mandar nada (o null)
    const el = e.electrico;
    if (!el.kcd1) return ['Enciende el KCD1: el ESP32 está apagado.', 'aviso'];
    if (!el.esp32_vivo) return ['El ESP32 no tiene energía (revisa el KCD1 y el fusible de 5 A).', 'mal'];
    if (el.paro) return ['El paro está apretado: suéltalo y luego pica «Rearmar tras el paro».', 'mal'];
    if (falloParo(e)) return ['Pica «Rearmar tras el paro» para que el ESP32 vuelva a aceptar órdenes.', 'aviso'];
    if (!e.twr) return [e.firmware && e.firmware.configurado ? 'Tu firmware no tiene la torre: estas órdenes solo están en el firmware de referencia del simulador.'
      : 'Esperando al ESP32…', 'aviso'];
    return null;
  }
  const sinHome = tw => !tw.home_e || !tw.home_p;
  function razonElev(e) {
    const b = bloqueo(e); if (b) return b[0];
    if (sinHome(e.twr)) return 'Falta Home: pica «Home».';
    if (pend) return 'Espera a que termine (o pica STOP).';
    if (e.twr.emp_mm > 5) return 'El empujador está afuera: guárdalo (0) primero.';
    return null;
  }
  function razonEmp(e) {
    const b = bloqueo(e); if (b) return b[0];
    if (sinHome(e.twr)) return 'Falta Home: pica «Home».';
    if (pend) return 'Espera a que termine (o pica STOP).';
    return null;
  }
  const altura = e => e.twr && e.twr.elev_mm >= 0 ? e.twr.elev_mm / 10 : e.torre.elevador.plataforma_cm;
  const empuje = e => e.twr && e.twr.emp_mm >= 0 ? e.twr.emp_mm / 10 : e.torre.empujador_cm;
  const limitar = (x, a, b) => Math.min(b, Math.max(a, x));

  function irA(cm) {
    const e = S.estado; if (!e) return; const r = razonElev(e); if (r) return avisarNo(r);
    cm = Math.round(limitar(cm, H_HOME, H_MAX) * 20) / 20;
    enviar(`ELEV {id} ${(cm / 100).toFixed(4)} ${(vel() / 1000).toFixed(3)}`, { tipo: 'elev', obj: cm, desde: e.torre.elevador.plataforma_cm });
  }
  function empA(cm) {
    const e = S.estado; if (!e) return; const r = razonEmp(e); if (r) return avisarNo(r);
    cm = Math.round(limitar(cm, 0, EMP_MAX) * 10) / 10;
    enviar(`EMP {id} ${(cm / 100).toFixed(4)}`, { tipo: 'emp', obj: cm, desde: e.torre.empujador_cm });
  }
  function avisarNo(r) { if (r) { msg = { texto: r, clase: 'aviso' }; pintarYa(); } }

  // ------------------------------------------------------------------ botones
  $('twHome').onclick = () => {
    const e = S.estado, b = e && bloqueo(e); if (b) return avisarNo(b[0]);
    if (pend) return avisarNo('Espera a que termine (o pica STOP).');
    enviar('HOME {id} TODO', { tipo: 'home' });
  };
  document.querySelectorAll('[data-sube]').forEach(b => b.onclick = () => {
    const e = S.estado; if (!e) return;
    irA((pend && pend.tipo === 'elev' ? pend.obj : altura(e)) + +b.dataset.sube);
  });
  document.querySelectorAll('[data-ir]').forEach(b => b.onclick = () => irA(+b.dataset.ir));
  document.querySelectorAll('[data-emp]').forEach(b => b.onclick = () => empA(+b.dataset.emp));
  document.querySelectorAll('[data-empd]').forEach(b => b.onclick = () => { const e = S.estado; if (e) empA(empuje(e) + +b.dataset.empd); });
  $('twStop').onclick = () => { mandar({ accion: 'usb_enviar', texto: 'STOP' }); pend = null; msg = { texto: 'Detenido con STOP.', clase: '' }; pintarYa(); };
  $('twFuerza').onclick = () => {
    const e = S.estado, b = e && bloqueo(e); if (b) return avisarNo(b[0]);
    if (e.twr.en) {
      if (!confirm('¿Soltar los motores? Se pierde el home' + (e.torre.elevador.avance_mm > 4 ? ' y con husillos de 8 mm la plataforma BAJA SOLA.' : '.'))) return;
      enviar('TORQUE {id} 0', { tipo: 'torque' });
    } else enviar('TORQUE {id} 1', { tipo: 'torque' });
  };
  $('twRearme').onclick = () => { mandar({ accion: 'usb_enviar', texto: 'REARME' }); msg = { texto: 'Rearme enviado. Ahora haz Home.', clase: '' }; pintarYa(); };
  $('twVel').oninput = e => { $('twVelV').textContent = e.target.value + ' mm/s'; };
  document.querySelectorAll('[data-falla]').forEach(b => b.onclick = () => mandar({ accion: 'falla_torre', cual: b.dataset.falla }));
  $('tFix').oninput = e => { $('tFixV').textContent = e.target.value; mandar({ accion: 'torre', que: 'fixtures', valor: +e.target.value }); };
  $('tVref').oninput = e => { const v = +e.target.value; $('tVrefV').textContent = `${v.toFixed(2)} V → ${(v / 0.8).toFixed(2)} A`; mandar({ accion: 'torre', que: 'vref', valor: v }); };
  $('tPlanB').onchange = e => mandar({ accion: 'torre', que: 'avance', valor: e.target.checked ? 0.008 : 0.002 });

  // ------------------------------------------------------------------ dibujo: picar o arrastrar para elegir
  const yDe = cm => 20 + (86 - cm) * 6.4, cmDe = y => 86 - (y - 20) / 6.4;
  const xDe = cm => 20 + cm * 16, cmDeX = x => (x - 20) / 16;
  function punto(svg, ev) {
    const r = svg.getBoundingClientRect(), vb = svg.viewBox.baseVal;
    return { x: (ev.clientX - r.left) * vb.width / r.width, y: (ev.clientY - r.top) * vb.height / r.height };
  }
  function arrastrable(svg, deEvento, soltar) {
    let activo = false;
    svg.addEventListener('pointerdown', ev => { activo = true; svg.setPointerCapture(ev.pointerId); hover = deEvento(punto(svg, ev)); pintarYa(); });
    svg.addEventListener('pointermove', ev => { if (activo || ev.pointerType === 'mouse') { hover = deEvento(punto(svg, ev)); pintarYa(); } });
    svg.addEventListener('pointerup', ev => { if (activo) { activo = false; soltar(deEvento(punto(svg, ev)).cm); } hover = null; pintarYa(); });
    svg.addEventListener('pointercancel', () => { activo = false; hover = null; pintarYa(); });
    svg.addEventListener('pointerleave', () => { if (!activo) { hover = null; pintarYa(); } });
  }
  arrastrable($('twTorre'), p => ({ eje: 'e', cm: Math.round(limitar(cmDe(p.y), H_HOME, H_MAX) * 20) / 20 }), irA);
  arrastrable($('twEmp'), p => ({ eje: 'p', cm: Math.round(limitar(cmDeX(p.x), 0, EMP_MAX) * 10) / 10 }), empA);

  function dibujarTorre(e, fin) {
    const t = e.torre, el = t.elevador, plat = el.plataforma_cm, y = yDe(plat);
    const lad = (el.der_cm - el.izq_cm) * 6.4 * 10 / 2;      // ladeo exagerado ×10 para que se vea
    const fc = (k, x, cy) => `<circle cx="${x}" cy="${cy}" r="5" fill="${fin.has(k) ? 'var(--bad)' : 'var(--ok)'}"><title>${k} ${fin.has(k) ? 'presionado (o cable roto)' : 'libre'}</title></circle>`;
    const marca = (cm, txt, cls = '') => `<line x1="22" x2="150" y1="${yDe(cm)}" y2="${yDe(cm)}" class="tw-m ${cls}"/><text x="154" y="${yDe(cm) + 3.5}" class="tw-t">${txt}</text>`;
    let s = `<rect x="22" y="${yDe(86)}" width="128" height="${yDe(36) - yDe(86)}" rx="6" class="tw-fondo"/>
      <line x1="34" x2="34" y1="${yDe(85)}" y2="${yDe(37)}" class="tw-husillo"/><line x1="138" x2="138" y1="${yDe(85)}" y2="${yDe(37)}" class="tw-husillo"/>
      <rect x="152" y="${yDe(H_BANDA) - 14}" width="44" height="5" rx="2" class="tw-banda"><title>banda (82.15 cm)</title></rect>
      ${marca(H_CARGA, 'carga', 'tw-carga')}${marca(H_HOME, 'abajo')}${marca(60, '60 cm', 'tw-tenue')}`;
    if (pend && pend.tipo === 'elev') s += `<line x1="22" x2="150" y1="${yDe(pend.obj)}" y2="${yDe(pend.obj)}" class="tw-obj"/>`;
    for (let k = 0; k < t.fixtures; k++) s += `<rect x="52" y="${y - 10 - k * 8}" width="68" height="6" rx="2" class="tw-fix"/>`;
    s += `<line x1="30" x2="142" y1="${y - lad}" y2="${y + lad}" class="tw-plat ${el.trabada ? 'mal' : ''}"/>`;
    if (hover && hover.eje === 'e') s += `<line x1="22" x2="150" y1="${yDe(hover.cm)}" y2="${yDe(hover.cm)}" class="tw-hover"/><text x="86" y="${yDe(hover.cm) - 5}" text-anchor="middle" class="tw-t tw-fuerte">${hover.cm.toFixed(2)} cm</text>`;
    else s += `<text x="86" y="${limitar(y + 17, 30, 352)}" text-anchor="middle" class="tw-t tw-fuerte">${plat.toFixed(2)} cm</text>`;
    s += `${fc('FC1', 34, yDe(H_HOME) + 9)}${fc('FC2', 138, yDe(H_HOME) + 9)}${fc('FC4', 138, yDe(H_FC4) - 10)}`;
    $('twTorre').innerHTML = s;
  }
  function dibujarEmp(e, fin) {
    const p = e.torre.empujador_cm, x = xDe(p);
    let s = `<line x1="20" x2="420" y1="44" y2="44" class="tw-riel"/>
      <text x="20" y="62" class="tw-t" text-anchor="middle">0</text><text x="420" y="62" class="tw-t" text-anchor="middle">25 cm</text>
      <circle cx="9" cy="44" r="5" fill="${fin.has('FC3') ? 'var(--bad)' : 'var(--ok)'}"><title>FC3 ${fin.has('FC3') ? 'presionado' : 'libre'}</title></circle>`;
    if (pend && pend.tipo === 'emp') s += `<line x1="${xDe(pend.obj)}" x2="${xDe(pend.obj)}" y1="18" y2="56" class="tw-obj"/>`;
    s += `<rect x="${x - 8}" y="30" width="16" height="24" rx="3" class="tw-carro"/>`;
    if (hover && hover.eje === 'p') s += `<line x1="${xDe(hover.cm)}" x2="${xDe(hover.cm)}" y1="18" y2="56" class="tw-hover"/><text x="${limitar(xDe(hover.cm), 30, 410)}" y="13" text-anchor="middle" class="tw-t tw-fuerte">${hover.cm.toFixed(1)} cm</text>`;
    else s += `<text x="${limitar(x, 30, 410)}" y="20" text-anchor="middle" class="tw-t tw-fuerte">${p.toFixed(1)} cm</text>`;
    $('twEmp').innerHTML = s;
  }

  // ------------------------------------------------------------------ estado en palabras
  function revisarRespuesta(e) {
    if (!pend) return;
    const l = e.monitor.find(x => x.includes(`EVT ${pend.id} `));
    if (l) {
      const [, , tipo, motivo] = l.slice(l.indexOf('EVT')).split(' ');
      if (tipo === 'DONE') {
        const t = { home: 'Home listo: ya sé dónde está todo.', elev: `Llegó a ${pend.obj?.toFixed(2)} cm.`, emp: `Empujador en ${pend.obj?.toFixed(1)} cm.`,
          torque: 'Motores con fuerza.', suelto: 'Motores sueltos: se perdió el home.', stop: 'Detenido.' }[motivo] || l;
        msg = { texto: t, clase: 'ok' };
      } else msg = { texto: FALLAS[motivo] || l, clase: 'mal' };
      pend = null;
    } else if (ahora() - pend.t0 > (pend.tipo === 'home' ? 120 : 90)) { pend = null; msg = { texto: 'El ESP32 no contestó a la orden.', clase: 'mal' }; }
  }
  function frase(e) {
    const b = bloqueo(e), t = e.torre, el = t.elevador, tw = e.twr;
    if (b) return [b[0], b[1], ''];
    if (pend) {
      if (pend.tipo === 'home') return ['Haciendo home…', '', 'El empujador regresa a su final y luego la plataforma baja hasta FC1 y FC2.'];
      if (pend.tipo === 'elev') {
        const falta = Math.abs(pend.obj - el.plataforma_cm) * 10 / vel() + 0.6;
        return [`${pend.obj > pend.desde ? 'Subiendo' : 'Bajando'} a ${pend.obj.toFixed(2)} cm…`, '', `Va en ${el.plataforma_cm.toFixed(2)} cm · faltan ~${Math.ceil(falta)} s`];
      }
      if (pend.tipo === 'emp') return [`Empujador a ${pend.obj.toFixed(1)} cm…`, '', `Va en ${t.empujador_cm.toFixed(1)} cm`];
      return ['Esperando respuesta del ESP32…', '', ''];
    }
    if (el.trabada) return ['La plataforma está trabada: un lado subió y el otro no.', 'mal',
      'El ESP32 no se entera (no mide los pasos reales). Revisa el STEP, la bobina y el driver de ese lado; luego STOP y Home.'];
    if (t.motores.some(m => Math.abs(m.rpm) > 0.5)) return ['La torre se está moviendo…', '',   // una orden que no salió de aquí (programa, misión, monitor)
      `Plataforma en ${el.plataforma_cm.toFixed(2)} cm, empujador en ${t.empujador_cm.toFixed(1)} cm`];
    if (sinHome(tw)) return ['Pica «Home» para empezar.', 'aviso', 'Sin home el ESP32 no sabe dónde está nada y no mueve la torre.'];
    if (tw.elev_mm >= 0 && Math.abs(tw.elev_mm / 10 - el.plataforma_cm) > 0.5) return [`El ESP32 cree que la plataforma está en ${(tw.elev_mm / 10).toFixed(2)} cm, pero está en ${el.plataforma_cm.toFixed(2)} cm.`, 'mal',
      'Perdió pasos. Haz Home otra vez.'];
    return [`Lista. Plataforma en ${el.plataforma_cm.toFixed(2)} cm, empujador en ${t.empujador_cm.toFixed(1)} cm.`, 'ok', ''];
  }
  function chips(e, fin) {
    const tw = e.twr, c = (txt, si, title = '') => `<span class="tw-chip ${si === null ? '' : si ? 'si' : 'no'}" title="${title}">${txt}</span>`;
    return (tw ? c(tw.home_e && tw.home_p ? 'Home ✓' : 'Sin home', tw.home_e && tw.home_p) + c(tw.en ? 'Con fuerza' : 'Motores sueltos', tw.en ? true : null) : '') +
      c(e.electrico.paro ? 'Paro apretado' : 'Paro suelto', !e.electrico.paro) +
      c(`${e.torre.fixtures} fixture${e.torre.fixtures === 1 ? '' : 's'}`, null) +
      ['FC1', 'FC2', 'FC3', 'FC4'].map(k => c(`${k} ${fin.has(k) ? '●' : '○'}`, null, fin.has(k) ? 'presionado o cable roto' : 'libre')).join('');
  }
  function botones(e) {
    const re = razonElev(e), rp = razonEmp(e), b = bloqueo(e), fp = falloParo(e);
    document.querySelectorAll('[data-sube],[data-ir]').forEach(x => { x.disabled = !!re; x.title = re || x.dataset.titulo || ''; });
    document.querySelectorAll('[data-emp],[data-empd]').forEach(x => { x.disabled = !!rp; x.title = rp || ''; });
    const rh = b ? b[0] : pend ? 'Espera a que termine (o pica STOP).' : '';
    $('twHome').disabled = !!rh; $('twHome').title = rh;
    $('twHome').classList.toggle('primario', !!e.twr && sinHome(e.twr));
    $('twFuerza').disabled = !!b; $('twFuerza').textContent = e.twr && e.twr.en ? 'Soltar motores' : 'Dar fuerza';
    $('twRearme').disabled = e.electrico.paro || !fp;
    $('twRearme').title = e.electrico.paro ? 'Primero suelta el paro' : fp ? '' : 'No hace falta: no hay falla por paro';
  }
  function drivers(e) {
    const t = e.torre, el = t.elevador;
    const dato = (titulo, valor, clase = '') => `<div class="dato"><b>${titulo}</b><span class="${clase}">${valor}</span></div>`;
    $('torreDatos').innerHTML =
      dato('Izq. / der.', `${el.izq_cm.toFixed(2)} / ${el.der_cm.toFixed(2)}`) +
      dato('Ladeo', `${el.ladeo_mm.toFixed(1)} mm${el.trabada ? ' · TRABADA' : ''}`, el.trabada ? 'mal' : Math.abs(el.ladeo_mm) > 1 ? 'aviso' : '') +
      dato('VL53L0X de la pila', `${t.vl_pila_mm} mm`) + dato('Corriente a 12 V', `${t.i_12v.toFixed(2)} A`);
    const filas = t.drivers.map(d => {
      const m = t.motores.find(x => x.driver === d.id);
      const mot = m ? `${esc(m.nombre)}${m.bobinas !== 'ok' ? ' · <span class="mal">' + esc(m.bobinas) + '</span>' : m.sentido < 0 ? ' · <span class="aviso">gira al revés</span>' : ''}` : '<span class="mal">ningún motor conectado</span>';
      const est = m && m.atascado ? '<span class="mal">atascado: pierde pasos</span>' : m && m.fuerza ? (m.rpm ? `${m.rpm.toFixed(0)} rpm` : 'con fuerza') : 'sin fuerza';
      return `<tr><td>A4988 #${d.n}<br><small>${esc(d.nombre)}</small></td><td>${mot}<br><small class="${d.energia ? 'ok' : 'tenue'}">${esc(d.motivo)}</small></td>
        <td>${est}${m && m.perdidos ? `<br><small>${m.perdidos} pasos perdidos</small>` : ''}</td><td>${d.micro ? '1/' + d.micro : '—'} · ${d.i.toFixed(2)} A<br><small class="${d.temp > 120 ? 'mal' : ''}">${d.temp.toFixed(0)} °C</small></td></tr>`;
    }).join('');
    $('torreDrivers').innerHTML = `<table><thead><tr><th>Driver</th><th>Motor y estado</th><th>Movimiento</th><th>Paso · I · T</th></tr></thead><tbody>${filas}</tbody></table>` +
      (t.avisos.length ? `<p class="mal">${esc(t.avisos[0])}</p>` : '');
  }

  function pintar(e) {
    ultimo = e;
    if (!e.torre) return;
    revisarRespuesta(e);
    const fin = new Set([...e.electrico.finales, ...e.electrico.finales_torre]);
    const [f, clase, detalle] = frase(e);
    $('twEstado').className = 'card tw-estado ' + (msg && msg.clase === 'mal' && !pend ? 'mal' : clase);
    $('twFrase').textContent = f;
    $('twDetalle').textContent = [detalle, msg && !pend ? msg.texto : ''].filter(Boolean).join(' · ');
    $('twChips').innerHTML = chips(e, fin);
    botones(e);
    dibujarTorre(e, fin);
    dibujarEmp(e, fin);
    if ($('torreDatos').closest('details').open) drivers(e);
  }
  function pintarYa() { if (ultimo) pintar(ultimo); }

  const antes = ws.onmessage;
  ws.onmessage = ev => {
    antes(ev);
    const m = JSON.parse(ev.data);
    if (m.tipo !== 'estado') return;
    if ($('p-torre').classList.contains('activa')) pintar(m);
    else { ultimo = m; revisarRespuesta(m); }
  };
})();
