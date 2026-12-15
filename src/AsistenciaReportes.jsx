/**
 * Reportes de asistencia: un periodo, no un día.
 *
 * ──────────────────────────────────────────────────────────────────────
 * POR QUE SE PIDE DIA POR DIA
 * ──────────────────────────────────────────────────────────────────────
 *
 * El sistema de asistencia resuelve la asistencia de UN día: para saber
 * si alguien faltó hay que saber antes si le tocaba trabajar, y eso
 * depende de la programación de ese día concreto. No hay endpoint de
 * rango, así que esta pantalla pide los días uno a uno y los junta aquí.
 *
 * Es más lento que una sola llamada y se nota —por eso hay contador de
 * progreso—, pero no necesita tocar el servidor, y un reporte que ya
 * funciona vale más que uno que espera a que alguien añada un endpoint.
 * Si algún día lo hay, lo único que cambia es `traerPeriodo`.
 *
 * El periodo se limita a 92 días. No por capricho: son 92 peticiones, y
 * a partir de ahí la espera deja de parecer una espera y parece que la
 * pantalla se colgó.
 *
 * ──────────────────────────────────────────────────────────────────────
 * LO QUE SE IMPRIME LLEVA SUS FILTROS
 * ──────────────────────────────────────────────────────────────────────
 *
 * Tanto el PDF como el Excel escriben arriba qué periodo, qué área y qué
 * trabajador se pidieron. Sin eso, dos reportes del mismo mes con
 * distinto número de filas no hay forma de explicarlos tres semanas
 * después, que es justo cuando alguien los compara.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  FaFileExcel, FaFilePdf, FaFilter, FaSpinner,
} from 'react-icons/fa';
import ExcelJS from 'exceljs';
import jsPDF from 'jspdf';
import autoTable from 'jspdf-autotable';

import { asistenciaDelArea, listarPersonas } from './asistenciaApi';
import logoJurp from './assets/jurp.png';
import './AsistenciaArea.css';
import './AsistenciaReportes.css';

const TOPE_DIAS = 92;
const A_LA_VEZ = 4;      // peticiones en paralelo; más no acelera y satura

const ROTULO = {
  completo: 'Completo',
  en_turno: 'En turno',
  tarde: 'Tarde',
  sin_marcar: 'Sin marcar',
  descanso: 'Descanso',
  sin_turno: 'No le toca',
};

const dd = (n) => String(n).padStart(2, '0');
const aISO = (d) => `${d.getFullYear()}-${dd(d.getMonth() + 1)}-${dd(d.getDate())}`;

function primeroDelMes() {
  const d = new Date();
  return aISO(new Date(d.getFullYear(), d.getMonth(), 1));
}

/** Los días del periodo, inclusive, como cadenas ISO. */
function diasEntre(desde, hasta) {
  const dias = [];
  const d = new Date(`${desde}T12:00:00`);
  const fin = new Date(`${hasta}T12:00:00`);
  while (d <= fin && dias.length <= TOPE_DIAS) {
    dias.push(aISO(d));
    d.setDate(d.getDate() + 1);
  }
  return dias;
}

/* El nombre de un trabajador, igual que lo arma la pestaña Personal:
   nombres y apellidos, y si no hay ninguno, su usuario. Nunca vacío,
   porque un desplegable con opciones en blanco no se puede usar. */
const nombreDe = (p) => (
  `${p.first_name || ''} ${p.last_name || ''}`.trim()
  || p.nombre_completo || p.nombre || p.username || `#${p.id}`
);

const bonito = (iso) => {
  if (!iso) return '';
  const [a, m, d] = iso.split('-');
  return `${d}/${m}/${a}`;
};

/* Horas trabajadas de una jornada, en horas decimales.
   Si la salida es menor que la entrada el turno cruzó la medianoche
   —los turnos de noche existen— y hay que sumarle un día. */
function horasDe(entrada, salida) {
  if (!entrada || !salida || !entrada.hora || !salida.hora) return null;
  const min = (h) => {
    const [hh, mm] = String(h).slice(0, 5).split(':').map(Number);
    return Number.isFinite(hh) && Number.isFinite(mm) ? hh * 60 + mm : null;
  };
  const a = min(entrada.hora);
  const b = min(salida.hora);
  if (a === null || b === null) return null;
  return Math.round(((b >= a ? b - a : b + 1440 - a) / 60) * 100) / 100;
}

/* Lo que el día dice de una marca y la tabla del día sí enseñaba: una
   marca observada o fuera de zona no puede verse igual que una limpia,
   tampoco en un papel que alguien va a firmar. */
function reparosDe(marca) {
  if (!marca) return '';
  const r = [];
  if (marca.estado === 'observada') r.push('observada');
  if (marca.estado === 'rechazada') r.push('RECHAZADA');
  if (marca.dentro_zona === false) r.push('fuera de zona');
  if (marca.offline) r.push('sin conexión');
  return r.join(', ');
}

export default function AsistenciaReportes() {
  const [desde, setDesde] = useState(primeroDelMes);
  const [hasta, setHasta] = useState(() => aISO(new Date()));
  const [area, setArea] = useState('');
  const [persona, setPersona] = useState('');
  const [conDescansos, setConDescansos] = useState(false);

  const [personas, setPersonas] = useState([]);
  const [areas, setAreas] = useState([]);
  const [filas, setFilas] = useState(null);
  const [cargando, setCargando] = useState(false);
  const [avance, setAvance] = useState({ hechos: 0, total: 0 });
  const [error, setError] = useState(null);
  const corrida = useRef(0);

  // El select de trabajadores sale del padrón, no de los días traídos:
  // si no, quien no tiene ningún día en el periodo no se podría elegir,
  // y ese es justo el caso que alguien quiere mirar.
  useEffect(() => {
    (async () => {
      const r = await listarPersonas({ soloActivos: true });
      if (!r.ok) return;
      // `trabajadores` y `areas`, que es como se llaman de verdad: lo
      // mismo que lee la pestaña Personal. La primera versión inventó
      // `personas` y el desplegable salía vacío sin decir nada.
      //
      // Sin comprobar que es una lista, un cuerpo inesperado haría
      // `.map(...)` sobre un objeto y dejaría la pantalla en blanco.
      const lista = (r.datos && r.datos.trabajadores) || [];
      setPersonas(Array.isArray(lista) ? lista : []);
      const sitios = (r.datos && r.datos.areas) || [];
      // Las áreas, de aquí: así el desplegable ya está lleno antes de
      // generar nada, no solo después de traer los días.
      if (Array.isArray(sitios) && sitios.length) setAreas(sitios);
    })();
  }, []);

  const traerPeriodo = useCallback(async () => {
    const dias = diasEntre(desde, hasta);
    if (dias.length === 0) {
      setError('El periodo está al revés: la fecha de inicio es posterior a la de fin.');
      return;
    }
    if (dias.length > TOPE_DIAS) {
      setError(`El periodo no puede pasar de ${TOPE_DIAS} días. Divídelo en dos.`);
      return;
    }

    const mia = corrida.current + 1;
    corrida.current = mia;
    setError(null);
    setCargando(true);
    setFilas(null);
    setAvance({ hechos: 0, total: dias.length });

    const juntadas = [];
    const areasVistas = new Map();
    let fallos = 0;

    for (let i = 0; i < dias.length; i += A_LA_VEZ) {
      if (corrida.current !== mia) return;   // alguien volvió a pedir
      const lote = dias.slice(i, i + A_LA_VEZ);
      // A propósito en serie por lotes: lanzar los 92 días de golpe
      // tumbaría al servidor de asistencia y no acabaría antes.
      const res = await Promise.all(lote.map((d) => asistenciaDelArea(d, area)));
      res.forEach((r, j) => {
        if (!r.ok) { fallos += 1; return; }
        const dia = lote[j];
        (r.datos.areas || []).forEach((a) => areasVistas.set(String(a.id), a.nombre));
        (r.datos.trabajadores || []).forEach((t) => {
          juntadas.push({ ...t, fecha: dia });
        });
      });
      if (corrida.current !== mia) return;
      setAvance({ hechos: Math.min(i + A_LA_VEZ, dias.length), total: dias.length });
    }

    if (corrida.current !== mia) return;
    setAreas([...areasVistas].map(([id, nombre]) => ({ id, nombre })));
    setFilas(juntadas);
    setCargando(false);
    if (fallos) {
      setError(`${fallos} de ${dias.length} días no se pudieron consultar; `
        + 'el reporte sale sin ellos.');
    }
  }, [desde, hasta, area]);

  // Lo que se ve y lo que se exporta son lo mismo, siempre.
  const vista = (filas || [])
    .filter((f) => !persona || String(f.id) === String(persona))
    /* Una marcación SIEMPRE sale, aunque ese día figure como descanso o
       como «no le toca».
       Esconderla es perder un hecho: alguien que cubre un turno, hace
       horas extra o marca un día que la programación no contemplaba
       desaparecería del reporte sin que nadie se entere de que falta
       algo. Y pasa de verdad: un trabajador dado de alta hoy marca hoy,
       y la programación del día se generó antes de que existiera.
       La casilla oculta días sin marca ni obligación, nada más. */
    .filter((f) => conDescansos
      || f.entrada || f.salida
      || (f.estado !== 'descanso' && f.estado !== 'sin_turno'))
    .sort((a, b) => (a.fecha === b.fecha
      ? String(a.nombre).localeCompare(String(b.nombre))
      : a.fecha.localeCompare(b.fecha)));

  const resumen = vista.reduce((acc, f) => {
    acc.dias += 1;
    if (f.entrada) acc.conMarca += 1;
    if (f.estado === 'tarde') acc.tarde += 1;
    if (f.estado === 'sin_marcar') acc.sinMarcar += 1;
    acc.minutosTarde += (f.entrada && f.entrada.tardanza_min) || 0;
    const h = horasDe(f.entrada, f.salida);
    if (h !== null) acc.horas += h;
    if (reparosDe(f.entrada) || reparosDe(f.salida)) acc.conReparos += 1;
    return acc;
  }, { dias: 0, conMarca: 0, tarde: 0, sinMarcar: 0, minutosTarde: 0, horas: 0, conReparos: 0 });

  const nombreArea = area
    ? (areas.find((a) => String(a.id) === String(area)) || {}).nombre || `área ${area}`
    : 'todas las áreas';
  const elegido = personas.find((p) => String(p.id) === String(persona));
  const nombrePersona = persona
    ? (elegido ? nombreDe(elegido) : `trabajador ${persona}`)
    : 'todo el personal';
  const pie = `${bonito(desde)} al ${bonito(hasta)} · ${nombreArea} · ${nombrePersona}`
    + `${conDescansos ? ' · con descansos' : ''}`;
  const baseNombre = `asistencia_${desde}_a_${hasta}`;

  const columnas = [
    'Fecha', 'Trabajador', 'Área', 'Turno', 'Entrada', 'Salida',
    'Horas', 'Tardanza', 'Dónde marcó', 'Estado', 'Reparos',
  ];

  const aFila = (f) => {
    const h = horasDe(f.entrada, f.salida);
    // Marcar un día que la programación no contemplaba no es un error,
    // pero tiene que verse: puede ser un relevo, horas extra, o un
    // turno que nadie programó y alguien tendrá que decidir si se paga.
    const sinProgramar = (f.entrada || f.salida)
      && (f.estado === 'sin_turno' || f.estado === 'descanso');
    const reparos = [
      sinProgramar ? 'marcó sin turno programado' : '',
      reparosDe(f.entrada),
      reparosDe(f.salida),
    ].filter(Boolean).join(' / ');
    return [
      bonito(f.fecha),
      f.nombre || '',
      f.area || '',
      f.turno ? `${f.turno.codigo} ${f.turno.entrada}–${f.turno.salida}` : '—',
      (f.entrada && f.entrada.hora) || '—',
      (f.salida && f.salida.hora) || '—',
      h === null ? '—' : h.toFixed(2),
      f.entrada && f.entrada.tardanza_min ? `${f.entrada.tardanza_min} min` : '—',
      (f.entrada && (f.entrada.zona || 'sin zona')) || '—',
      ROTULO[f.estado] || f.estado || '',
      reparos || '',
    ];
  };

  /* El logo, como dato. jsPDF y ExcelJS no leen una URL: necesitan los
     bytes. Si falla —y puede fallar— el reporte sale sin él, que es
     mejor que no salir. */
  async function logoComoDato() {
    try {
      const res = await fetch(logoJurp);
      const blob = await res.blob();
      return await new Promise((ok, mal) => {
        const fr = new FileReader();
        fr.onload = () => ok(fr.result);
        fr.onerror = mal;
        fr.readAsDataURL(blob);
      });
    } catch {
      return null;
    }
  }

  async function aPDF() {
    const doc = new jsPDF({ orientation: 'landscape', unit: 'mm', format: 'a4' });
    const W = doc.internal.pageSize.getWidth();
    const H = doc.internal.pageSize.getHeight();
    const logo = await logoComoDato();

    doc.setFillColor(11, 42, 91);
    doc.rect(0, 0, W, 24, 'F');
    if (logo) {
      try { doc.addImage(logo, 'PNG', 10, 4.5, 15, 15); } catch { /* sin logo */ }
    }
    doc.setTextColor(255);
    doc.setFont('helvetica', 'bold'); doc.setFontSize(13);
    doc.text('REPORTE DE ASISTENCIA', logo ? 29 : 12, 11);
    doc.setFont('helvetica', 'normal'); doc.setFontSize(8.5);
    doc.text('Junta de Riego Presurizado Moche Virú Chao', logo ? 29 : 12, 17.5);
    doc.setFontSize(8);
    doc.text(`Emitido ${new Date().toLocaleString('es-PE')}`, W - 10, 17.5, { align: 'right' });

    doc.setTextColor(70, 80, 95); doc.setFontSize(8.5);
    doc.text(pie, 10, 31);

    const tarjetas = [
      ['Días', String(resumen.dias)],
      ['Con marca', String(resumen.conMarca)],
      ['Tardanzas', String(resumen.tarde)],
      ['Sin marcar', String(resumen.sinMarcar)],
      ['Min. tarde', String(resumen.minutosTarde)],
      ['Horas', resumen.horas.toFixed(1)],
    ];
    const ancho = (W - 20 - 5 * 3) / 6;
    tarjetas.forEach(([t, v], i) => {
      const x = 10 + i * (ancho + 3);
      doc.setDrawColor(226, 232, 240); doc.setFillColor(248, 250, 252);
      doc.roundedRect(x, 35, ancho, 15, 2, 2, 'FD');
      doc.setTextColor(100, 116, 139); doc.setFontSize(7);
      doc.text(t.toUpperCase(), x + 3, 40.5);
      doc.setTextColor(30, 41, 59); doc.setFont('helvetica', 'bold'); doc.setFontSize(10.5);
      doc.text(v, x + 3, 47);
      doc.setFont('helvetica', 'normal');
    });

    autoTable(doc, {
      head: [columnas],
      body: vista.map(aFila),
      startY: 54,
      margin: { left: 10, right: 10, bottom: 14 },
      styles: { fontSize: 7.2, cellPadding: 1.6 },
      headStyles: { fillColor: [11, 42, 91], textColor: 255, fontSize: 7.4 },
      alternateRowStyles: { fillColor: [247, 250, 253] },
      // Lo que no cuadra, en rojo. Un reporte que hay que leer dos veces
      // para encontrar la fila mala no sirve de mucho.
      didParseCell: (d) => {
        if (d.section !== 'body') return;
        const fila = vista[d.row.index];
        if (!fila) return;
        if (d.column.index === 9 && (fila.estado === 'sin_marcar' || fila.estado === 'tarde')) {
          d.cell.styles.textColor = [176, 35, 42];
          d.cell.styles.fontStyle = 'bold';
        }
        if (d.column.index === 10 && d.cell.raw) {
          d.cell.styles.textColor = [176, 35, 42];
        }
      },
      didDrawPage: () => {
        const p = doc.internal.getNumberOfPages();
        doc.setFontSize(7.5); doc.setTextColor(130, 140, 155);
        doc.text(`Página ${p}`, W - 10, H - 7, { align: 'right' });
        doc.text(pie, 10, H - 7);
      },
    });

    doc.save(`${baseNombre}.pdf`);
  }

  async function aExcel() {
    const wb = new ExcelJS.Workbook();
    wb.creator = 'NEXHYDRO · JURP';
    wb.created = new Date();
    const hoja = wb.addWorksheet('Asistencia', {
      pageSetup: { orientation: 'landscape', fitToPage: true, fitToWidth: 1 },
    });

    const logo = await logoComoDato();
    if (logo) {
      try {
        const id = wb.addImage({ base64: logo, extension: 'png' });
        hoja.addImage(id, { tl: { col: 0.2, row: 0.2 }, ext: { width: 54, height: 54 } });
      } catch { /* sin logo */ }
    }

    hoja.mergeCells('B1:K1');
    hoja.getCell('B1').value = 'REPORTE DE ASISTENCIA';
    hoja.getCell('B1').font = { bold: true, size: 14, color: { argb: 'FF0B2A5B' } };
    hoja.mergeCells('B2:K2');
    hoja.getCell('B2').value = 'Junta de Riego Presurizado Moche Virú Chao';
    hoja.getCell('B2').font = { size: 10, color: { argb: 'FF46505F' } };
    hoja.mergeCells('B3:K3');
    hoja.getCell('B3').value = `${pie} · generado ${new Date().toLocaleString('es-PE')}`;
    hoja.getCell('B3').font = { size: 9, color: { argb: 'FF666666' } };
    hoja.getRow(1).height = 20;
    hoja.getRow(2).height = 14;

    hoja.addRow([]);
    hoja.addRow([
      'Días', resumen.dias, 'Con marca', resumen.conMarca,
      'Tardanzas', resumen.tarde, 'Sin marcar', resumen.sinMarcar,
      'Minutos tarde', resumen.minutosTarde, 'Horas', Number(resumen.horas.toFixed(2)),
    ]).eachCell((c, n) => {
      if (n % 2 === 1) c.font = { bold: true, color: { argb: 'FF46505F' }, size: 9 };
    });
    hoja.addRow([]);

    const fh = hoja.addRow(columnas);
    fh.eachCell((c) => {
      c.font = { bold: true, color: { argb: 'FFFFFFFF' } };
      c.fill = { type: 'pattern', pattern: 'solid', fgColor: { argb: 'FF0B2A5B' } };
      c.alignment = { vertical: 'middle', horizontal: 'center' };
    });
    const filaCabecera = fh.number;

    vista.forEach((f) => {
      const datos = aFila(f);
      const fila = hoja.addRow(datos);
      // Las horas, como número: en texto no se pueden sumar, y sumarlas
      // es lo primero que hace quien abre esto.
      const h = horasDe(f.entrada, f.salida);
      if (h !== null) fila.getCell(7).value = h;
      if (f.estado === 'sin_marcar' || f.estado === 'tarde') {
        fila.getCell(10).font = { bold: true, color: { argb: 'FFB0232A' } };
      }
      if (datos[10]) fila.getCell(11).font = { color: { argb: 'FFB0232A' } };
    });

    hoja.columns = [12, 30, 16, 20, 10, 10, 9, 11, 22, 13, 24]
      .map((width) => ({ width }));
    hoja.autoFilter = {
      from: { row: filaCabecera, column: 1 },
      to: { row: filaCabecera, column: columnas.length },
    };
    hoja.views = [{ state: 'frozen', ySplit: filaCabecera }];

    const buffer = await wb.xlsx.writeBuffer();
    const url = URL.createObjectURL(new Blob([buffer],
      { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }));
    const a = document.createElement('a');
    a.href = url; a.download = `${baseNombre}.xlsx`; a.click();
    URL.revokeObjectURL(url);
  }

  const hayQueExportar = vista.length > 0;

  return (
    <div className="asi">
      <header className="asi-cab">
        <div className="asi-titulo">
          <FaFilter />
          <div>
            <h1>Reportes de asistencia</h1>
            <span className="asi-empresa">Un periodo completo, en PDF o Excel</span>
          </div>
        </div>
      </header>

      <div className="rep-filtros">
        <label>
          Desde
          <input type="date" value={desde} onChange={(e) => setDesde(e.target.value)} />
        </label>
        <label>
          Hasta
          <input type="date" value={hasta} onChange={(e) => setHasta(e.target.value)} />
        </label>
        <label>
          Área
          <select value={area} onChange={(e) => setArea(e.target.value)}>
            <option value="">Todas</option>
            {areas.map((a) => <option key={a.id} value={a.id}>{a.nombre}</option>)}
          </select>
        </label>
        <label>
          Trabajador
          <select value={persona} onChange={(e) => setPersona(e.target.value)}>
            <option value="">Todos</option>
            {personas.map((p) => (
              <option key={p.id} value={p.id}>{nombreDe(p)}</option>
            ))}
          </select>
        </label>
        <label className="rep-check">
          <input
            type="checkbox" checked={conDescansos}
            onChange={(e) => setConDescansos(e.target.checked)}
          />
          Incluir descansos
        </label>
        <button className="asi-boton" onClick={traerPeriodo} disabled={cargando}>
          {cargando ? <FaSpinner className="girando" /> : <FaFilter />}
          {cargando ? `${avance.hechos}/${avance.total} días` : 'Generar'}
        </button>
      </div>

      {error && <div className="asi-error">{error}</div>}

      {filas && (
        <>
          <div className="asi-resumen">
            <div className="asi-dato"><b>{resumen.dias}</b><span>Días</span></div>
            <div className="asi-dato ok"><b>{resumen.conMarca}</b><span>Con marca</span></div>
            <div className="asi-dato tarde"><b>{resumen.tarde}</b><span>Tardanzas</span></div>
            <div className="asi-dato falta"><b>{resumen.sinMarcar}</b><span>Sin marcar</span></div>
            <div className="asi-dato"><b>{resumen.minutosTarde}</b><span>Min. tarde</span></div>
            <div className="asi-dato"><b>{resumen.horas.toFixed(1)}</b><span>Horas</span></div>
          </div>

          <div className="rep-acciones">
            <button className="asi-boton-sec" onClick={aPDF} disabled={!hayQueExportar}>
              <FaFilePdf /> PDF
            </button>
            <button className="asi-boton-sec" onClick={aExcel} disabled={!hayQueExportar}>
              <FaFileExcel /> Excel
            </button>
            {resumen.conReparos > 0 && (
              <span className="rep-reparos">
                {resumen.conReparos} jornada(s) con marcas observadas, rechazadas o
                fuera de zona. Van señaladas en el reporte.
              </span>
            )}
          </div>

          <div className="asi-tabla-caja">
            <table className="asi-tabla">
              <thead>
                <tr>{columnas.map((c) => <th key={c}>{c}</th>)}</tr>
              </thead>
              <tbody>
                {vista.map((f, i) => {
                  const celdas = aFila(f);
                  const malo = f.estado === 'sin_marcar' || f.estado === 'tarde';
                  return (
                    <tr key={`${f.fecha}-${f.id}-${i}`}>
                      {celdas.map((c, j) => (
                        <td key={j} className={(j === 9 && malo) || (j === 10 && c) ? 'rep-malo' : ''}>
                          {c}
                        </td>
                      ))}
                    </tr>
                  );
                })}
                {vista.length === 0 && (
                  <tr>
                    <td colSpan={columnas.length} className="asi-vacio">
                      Ningún día del periodo con esos filtros. Si esperabas ver
                      descansos, marca «Incluir descansos».
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
