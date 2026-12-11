// Contra qué se mide el avance de una incidencia.
//
// El caso que originó esto: INCIDENTE-005, con seis partidas escritas a mano,
// enseñaba 141 partidas y S/ 1,720,837.93 de otra obra.

import assert from 'node:assert/strict';
import test from 'node:test';

import { baseDelAvance, resumenAvance } from '../src/avancePresupuesto.js';

// El presupuesto de OTRA obra, que es lo que /partidas/ devuelve cuando el
// sujeto no tiene obra con la que acotar.
const CATALOGO = [
  { id: 900, codigo: '01.01.03', descripcion: 'Habilitacion de acceso provisional',
    unidad: 'Km', metrado: '0.23', ejecutado: '0.23', precio: '18000', ruta: '[["01","Trabajos Preliminares"]]' },
  { id: 901, codigo: '01.02.01.01', descripcion: 'Descolmatación de cauce de rio',
    unidad: 'm3', metrado: '358.20', ejecutado: '358.20', precio: '21.53', ruta: '[["01","Trabajos Preliminares"]]' },
  { id: 902, codigo: '01.02.03.01', descripcion: 'Flete terrestre y rural',
    unidad: 'Glb', metrado: '1.00', ejecutado: '0.00', precio: '41067.93', ruta: '[["01","Trabajos Preliminares"]]' },
];

// Lo que la incidencia escribió: dos títulos y cuatro partidas, sin precio.
const PROGRAMADO = [
  { id: 1, codigo: '01', descripcion: 'Movimiento de Tierras', es_titulo: true },
  { id: 2, codigo: '01.01', descripcion: 'Habilitación de Camino de acceso',
    unidad: 'm', metrado: '20', ejecutado: '20', precio: '' },
  { id: 3, codigo: '01.02', descripcion: 'Descolmatacion de Cauce',
    unidad: 'm3', metrado: '700', ejecutado: '350', precio: '' },
  { id: 4, codigo: '02', descripcion: 'Enrocado', es_titulo: true },
  { id: 5, codigo: '02.01', descripcion: 'Perfilado y Refine talud de dique',
    unidad: 'm2', metrado: '50', ejecutado: '0', precio: '' },
  { id: 6, codigo: '02.02', descripcion: 'Acomodo de roca',
    unidad: 'm3', metrado: '100', ejecutado: '0', precio: '' },
];

test('una incidencia mide contra lo suyo, no contra el catálogo', () => {
  const base = baseDelAvance({
    progDetalle: PROGRAMADO, partidas: CATALOGO, partidasDelParte: CATALOGO,
  });
  assert.equal(base.length, 4, 'las cuatro partidas, sin los dos títulos');
  assert.deepEqual(
    base.map((p) => p.descripcion),
    ['Habilitación de Camino de acceso', 'Descolmatacion de Cauce',
      'Perfilado y Refine talud de dique', 'Acomodo de roca'],
  );
});

test('los títulos no entran: sumarían el metrado de sus hijos', () => {
  const base = baseDelAvance({ progDetalle: PROGRAMADO, partidas: [], partidasDelParte: [] });
  assert.ok(base.every((p) => !p.es_titulo));
});

test('sin programado se cae a lo que ofrece el parte', () => {
  const base = baseDelAvance({
    progDetalle: [], partidas: CATALOGO, partidasDelParte: [CATALOGO[0]],
  });
  assert.equal(base.length, 1);
});

test('sin programado y sin parte no se inventa nada', () => {
  assert.deepEqual(baseDelAvance({}), []);
});

test('el ejecutado del catálogo NO pisa al del sujeto', () => {
  // La misma partida, con id compartido: el catálogo dice 358.20 ejecutados
  // porque suma lo de todo el mundo; esta incidencia lleva 350.
  const programado = [{
    id: 901, codigo: '01.02', descripcion: 'Descolmatacion de Cauce',
    unidad: 'm3', metrado: '700', ejecutado: '350', precio: '',
  }];
  const [p] = baseDelAvance({ progDetalle: programado, partidas: CATALOGO, partidasDelParte: [] });
  assert.equal(p.ejecutado, '350', 'manda lo del sujeto');
  assert.equal(p.metrado, '700');
  // Del catálogo se aprovecha lo que lo programado no trae.
  assert.equal(p.ruta, '[["01","Trabajos Preliminares"]]');
});

test('sin precios se mide por metrado y se dice que no hay importe', () => {
  const base = baseDelAvance({ progDetalle: PROGRAMADO, partidas: [], partidasDelParte: [] });
  const r = resumenAvance(base);
  assert.equal(r.sinPrecios, true);
  assert.equal(r.presupuestado, 0);
  // 100% + 50% + 0% + 0% entre cuatro.
  assert.equal(r.avanceMedio.toFixed(2), '37.50');
  assert.equal(r.avance.toFixed(2), '37.50');
});

test('una partida pasada del 100% no tapa a las que no se empezaron', () => {
  const base = [
    { metrado: '10', ejecutado: '90', precio: '' },   // 900%
    { metrado: '10', ejecutado: '0', precio: '' },
  ];
  assert.equal(resumenAvance(base).avanceMedio.toFixed(2), '50.00');
});

test('con precios se valoriza en soles', () => {
  const base = [
    { metrado: '100', ejecutado: '50', precio: '10' },   // 1000 de 1000... no
    { metrado: '100', ejecutado: '100', precio: '10' },
  ];
  const r = resumenAvance(base);
  assert.equal(r.sinPrecios, false);
  assert.equal(r.presupuestado, 2000);
  assert.equal(r.ejecutado, 1500);
  assert.equal(r.avance.toFixed(2), '75.00');
});

test('metrado en cero no revienta la división', () => {
  const r = resumenAvance([{ metrado: '0', ejecutado: '5', precio: '0' }]);
  assert.equal(Number.isFinite(r.avanceMedio), true);
  assert.equal(r.avanceMedio, 0);
});
