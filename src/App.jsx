import { useState, useEffect } from 'react';
import { cargarPermisos, olvidarPermisos, puedoVer, hayPermisos }
  from './permisos';
import './App.css';
import MapaChavimochic from './Mapa';
import Login from './Login';
import Nexhidra from './Nexhidra';
import RailGIS from './RailGIS';
import './IncidentesGIS.css';
import './EstadisticasGIS.css';
import './ReportesGIS.css';
import './MaquinariaGIS.css';
import Incidentes from './Incidentes';
import AvanceObra from './AvanceObra';
import ReporteConvenio from './ReporteConvenio';
import RendicionPetroleo from './RendicionPetroleo';
import Actividades from './Actividades';
import Proyectos from './Proyectos';
import Estadisticas from './Estadisticas';
import Vigilancia from './Vigilancia';
import Reportes from './Reportes';
import Maquinaria from './Maquinaria';
import Partes from './Partes';
import MapaInventario from './MapaInventario';
import ReportesInventario from './ReportesInventario';
import CampaniasInventario from './CampaniasInventario';
import MantenedorAltas from './MantenedorAltas';
import MapaTematico from './MapaTematico';
import { FaUserCircle, FaSignOutAlt, FaBars, FaMapMarkedAlt, FaListUl, FaChartPie, FaShieldAlt, FaFilePdf, FaTruck, FaClipboardList, FaClipboardCheck, FaDraftingCompass, FaChartLine, FaHardHat, FaFolderOpen, FaCalendarAlt, FaMobileAlt, FaUserTag, FaWater, FaFlask, FaFileContract, FaGasPump, FaRoute, FaPlusCircle, FaUserClock } from 'react-icons/fa';
import logo from './assets/logo1.png';
import EquiposEnlazados from './EquiposEnlazados';
import AsistenciaArea from './AsistenciaArea';
import { olvidarAsistencia } from './asistencia';
import Monitoreos from './Monitoreos';
import Hydrometrix from './Hydrometrix';

/* HYDROMETRIX YA NO SALE FUERA. Esta tarjeta mandaba a
 * http://sistema.jriegopresurizado.org.pe/ —el sistema viejo, y encima por
 * http: usuario y clave viajaban en claro—. Ahora entra en NEXHYDRO como
 * PLUVIRA y SENTRIA, con el mismo padrón de usuarios: el login pega contra
 * ese mismo servidor, así que las credenciales de siempre valen. */

/* Menu completo. "apps" indica desde que tarjeta de NEXHIDRO se ve cada opcion. */
// El menú se agrupa por MÓDULO. Cada entrada con `seccion: true` es una
// cabecera plegable; las opciones que vienen debajo le pertenecen hasta la
// siguiente cabecera. `modulo` es la clave del logo y el color en RailGIS.
const MENU = [
  { clave: 'sec-pluvira', seccion: true, modulo: 'pluvira', apps: ['pluvira'] },
  { clave: 'mapa',         titulo: 'Monitoreo GIS', icono: <FaMapMarkedAlt />,  apps: ['pluvira'] },
  { clave: 'lista',        titulo: 'Incidentes',    icono: <FaListUl />,        apps: ['pluvira'] },
  // Los hallazgos de recorrido van aparte, con su propia numeración
  // (HALLAZGO-007-04112026) y sin mezclarse con Incidentes: el mismo
  // registro bajo dos códigos distintos es la forma más rápida de que dos
  // personas discutan sobre cuál es el bueno. Se atienden igual —el mismo
  // costeo y el mismo parte diario—, y lo hacen con la misma pantalla.
  //
  // No es soloAdmin: quien recorre un tramo tiene que poder volver a lo que
  // encontró, y lo que ve es lo mismo que en Incidentes.
  { clave: 'hallazgos',    titulo: 'Hallazgos de recorrido', icono: <FaClipboardCheck />, apps: ['pluvira'] },
  // Pegado a Incidentes porque es de donde salen los suyos: un hallazgo de
  // un recorrido se registra con el mismo formulario.
  // Solo administración: quien reparte los tramos es Gerencia, y al que solo
  // va a recorrer el suyo esta pantalla no le dice nada —lo suyo lo ve en la
  // app, con sus tramos y nada más—.
  { clave: 'monitoreos',   titulo: 'Monitoreo de Sistema Hidráulico', icono: <FaRoute />, apps: ['pluvira'], soloAdmin: true },
  { clave: 'vigilancia',   titulo: 'Vigilancia',    icono: <FaShieldAlt />,     apps: ['sentria'] },
  // SENTRIA tiene su propio padrón: no comparte cuentas con el sistema de
  // riego. Por eso es otra entrada de menú y no la misma pantalla con los
  // mismos usuarios —son dos listas de personas distintas, aunque algunas
  // sean la misma persona.
  { clave: 'usuarios-sentria', titulo: 'Usuarios', icono: <FaUserTag />,        apps: ['sentria'], soloAdmin: true },
  // HYDROMETRIX: las dos pantallas de los operadores del Lateral 10.
  { clave: 'distribucion',  titulo: 'Distribución',   icono: <FaWater />,        apps: ['hydrometrix'] },
  { clave: 'calidad-agua',  titulo: 'Calidad de Agua', icono: <FaFlask />,       apps: ['hydrometrix'] },
  { clave: 'estadisticas', titulo: 'Estadísticas',  icono: <FaChartPie />,      apps: ['pluvira'] },
  { clave: 'reportes',     titulo: 'Pronósticos Meteorológicos', icono: <FaFilePdf />, apps: ['pluvira'] },
  { clave: 'maquinaria',   titulo: 'Maquinaria',    icono: <FaTruck />,         apps: ['pluvira'] },
  { clave: 'partes',       titulo: 'Partes Diarios', icono: <FaClipboardList />, apps: ['pluvira'] },
  // Va justo después de Partes Diarios porque se alimenta de ellos: el metrado
  // que se imputa en el parte es lo que esta pantalla valoriza.
  // El orden del menú cuenta la secuencia de uso, y aquí la secuencia no es
  // opcional: se crea el PROYECTO, se le importa el presupuesto, y solo
  // entonces hay partidas que las ACTIVIDADES puedan imputar. Por eso
  // Proyectos va primero y Avance de Obra al final.
  { clave: 'proyectos',    titulo: 'Proyectos',      icono: <FaFolderOpen />,    apps: ['pluvira'] },
  { clave: 'actividades',  titulo: 'Actividades',    icono: <FaHardHat />,       apps: ['pluvira'] },
  { clave: 'obra',         titulo: 'Avance de Obra', icono: <FaChartLine />,     apps: ['pluvira'] },
  // Detras de Avance de Obra porque es lo ultimo de la secuencia: primero se
  // controla la obra en soles, y de ahi sale el reporte fisico que se manda
  // fuera. Son dos pantallas y no una: aquella es para dentro, esta para la
  // JUCH, y mezclarlas daria un papel con la mitad de mas para cada lector.
  { clave: 'reporte-obra', titulo: 'Reporte de Avance', icono: <FaFileContract />, apps: ['pluvira'] },
  // Detras del reporte: es el otro papel que sale fuera, y el unico que
  // ademas guarda evidencia. Va por proyecto, como aquel.
  { clave: 'rendicion',    titulo: 'Rendición de Petróleo', icono: <FaGasPump />, apps: ['pluvira'] },
  // Va al final de PLUVIRA porque no es una pantalla de trabajo diario: se
  // entra cuando alguien cambio de celular o se le perdio, no todos los dias.
  { clave: 'equipos',      titulo: 'Usuarios y equipos', icono: <FaMobileAlt />,  apps: ['pluvira'], soloAdmin: true },
  // Junto a Usuarios y equipos porque las dos son gestion de personas. Mira
  // al sistema de asistencia, que es otro: aqui solo se consulta el area.
  { clave: 'asistencia',   titulo: 'Asistencia',     icono: <FaUserClock />,  apps: ['pluvira'], soloAdmin: true },
  // Inventario: rótulo de sección y sus dos vistas, al final del menú.
  { clave: 'sec-inventario', seccion: true, modulo: 'inventario', apps: ['pluvira'] },
  { clave: 'inv-mapa',     titulo: 'Monitoreo GIS', icono: <FaMapMarkedAlt />,   apps: ['pluvira'] },
  // Campañas va pegada al mapa porque es su contracara: el mapa enseña dónde
  // está cada estructura, ésta enseña qué se evaluó y cuánto falta del año.
  { clave: 'inv-campanias', titulo: 'Campañas',     icono: <FaCalendarAlt />,    apps: ['pluvira'] },
  // Lo que llega de campo y todavía no es inventario. Va junto a Campañas
  // porque es la otra mitad del trabajo del año: una enseña lo evaluado, la
  // otra lo encontrado que aún nadie ha firmado.
  { clave: 'inv-altas',    titulo: 'Estructuras nuevas', icono: <FaPlusCircle />, apps: ['pluvira'] },
  { clave: 'inv-laminas',  titulo: 'Mapas temáticos', icono: <FaDraftingCompass />, apps: ['pluvira'] },
  { clave: 'inv-reportes', titulo: 'Reportes',      icono: <FaClipboardCheck />, apps: ['pluvira'] },
];

const PRIMERA_VISTA = {
  sentria: 'vigilancia',
  hydrometrix: 'distribucion',
  pluvira: 'mapa',
};
const vistaInicial = (app) => PRIMERA_VISTA[app] || 'mapa';

/* Las vistas validas salen del propio menu: lo que no este aqui no se acepta
   desde la URL, para que un hash cualquiera no deje la pantalla en blanco. */
const VISTAS = new Set(MENU.filter((m) => !m.seccion).map((m) => m.clave));

/* La pantalla abierta va en el hash (#equipos).

   Antes la vista vivia solo en memoria: recargar desde cualquier pantalla
   devolvia al mapa. Molesto siempre, y peor cuando lo que se queria era
   justamente recargar para ver un cambio recien desplegado. Tambien hacia
   imposible compartir el enlace de una pantalla concreta. */
const vistaDeURL = () => {
  const v = (window.location.hash || '').replace(/^#\/?/, '');
  return VISTAS.has(v) ? v : null;
};

/* Lee ?app=pluvira | ?app=sentria de la URL. Sirve para abrir cada login
   directo en una pestaña nueva, saltando la intro. */
const appDeURL = () => {
  const a = new URLSearchParams(window.location.search).get('app');
  return a === 'pluvira' || a === 'sentria' || a === 'hydrometrix' ? a : null;
};

function App() {
  const [token, setToken] = useState(localStorage.getItem('userToken'));
  const [nombreUsuario, setNombreUsuario] = useState(localStorage.getItem('userName') || '');

  // Que tarjeta de NEXHIDRO se eligio: define que opciones de menu se muestran.
  const [appElegida, setAppElegida] = useState(
    () => appDeURL() || localStorage.getItem('appElegida') || 'pluvira'
  );

  // Intro NEXHIDRO: se muestra antes del login. Si ya hay sesión activa se salta.
  const [mostrarIntro, setMostrarIntro] = useState(
    () => !appDeURL() && !localStorage.getItem('userToken')
  );

  /* Un contador, no un booleano: se incrementa cuando los permisos
   * cambian para que el menú se vuelva a pintar. Los permisos viven fuera
   * de React —los consultan pantallas que no son hijas unas de otras— y
   * esto es lo único que React necesita saber de ellos. */
  const [versionPermisos, setVersionPermisos] = useState(0);

  const [menuPerfilAbierto, setMenuPerfilAbierto] = useState(false);
  const [menuLateralAbierto, setMenuLateralAbierto] = useState(true);
  const [vistaActual, setVistaActual] = useState(
    () => vistaDeURL()
      || vistaInicial(appDeURL() || localStorage.getItem('appElegida') || 'pluvira')
  );

  // Si se entro por URL directa, dejamos la eleccion guardada.
  useEffect(() => {
    const desdeURL = appDeURL();
    if (desdeURL) localStorage.setItem('appElegida', desdeURL);
  }, []);

  /* Los permisos, en cuanto hay sesión.
   *
   * SIN ESPERARLOS PARA PINTAR. Mientras no se sepan, `puedoVer` dice que
   * sí a todo: el menú sale entero y, si resulta que algo no le tocaba, se
   * esconde un instante después. Al revés —esconderlo todo hasta saber—
   * daría una pantalla vacía en cada carga y en cada corte de red, que es
   * mucho peor que un parpadeo. */
  useEffect(() => {
    if (!token) return;
    let vivo = true;
    cargarPermisos(true).then(() => {
      if (vivo) setVersionPermisos((v) => v + 1);
    });
    return () => { vivo = false; };
  }, [token]);
  // ID del incidente que se debe abrir automáticamente al entrar a la vista
  // Incidentes (usado por el enlace desde el Panel de Maquinaria).
  const [incidenteAbrir, setIncidenteAbrir] = useState(null);
  // Activo del inventario a abrir al entrar al mapa: { tipo, fid, lat, lng }.
  const [activoAbrir, setActivoAbrir] = useState(null);

  // Opciones visibles segun la app elegida, y las de administrador solo a
  // quien lo sea. El endpoint ya las protege -responde 403-, pero ofrecer en
  // el menu algo que va a fallar hace que el usuario crea que el sistema
  // esta roto. Solo se esconde cuando se SABE que no es administrador: si el
  // login no lo dijo, se deja a la vista, que es lo de hoy.
  const menuVisible = MENU.filter((m) => {
    if (!m.apps.includes(appElegida)) return false;

    /* LA REJILLA MANDA SOBRE soloAdmin. Cuando el servidor sirve permisos
     * por pantalla, esa es la respuesta: `soloAdmin` era la aproximación
     * que había mientras no existía nada mejor, y mantener las dos reglas
     * a la vez daría pantallas que se dan por un lado y se quitan por el
     * otro sin que nadie sepa cuál gana. Los rótulos de sección no tienen
     * permiso propio: se quedan, y abajo se quitan los que se queden
     * huérfanos. */
    if (hayPermisos() && !m.seccion) return puedoVer(m.clave);

    if (!m.soloAdmin) return true;
    let marca = null;
    try { marca = localStorage.getItem('userEsAdmin'); } catch { marca = null; }
    return marca !== 'no';
  }).filter((m, i, lista) => {
    // Un rótulo de sección sin ninguna pantalla debajo es una cabecera
    // suelta: se entiende como que algo falta y no como que no hay nada.
    if (!m.seccion) return true;
    const siguiente = lista[i + 1];
    return !!siguiente && !siguiente.seccion;
  });

  /* Si la pantalla abierta deja de estar permitida, se sale de ella.
   * Quedarse dentro enseñaría una pantalla llena de 403 a quien ya no
   * tiene por qué verla. `versionPermisos` está en las dependencias
   * porque es lo que avisa de que la respuesta ya llegó. */
  useEffect(() => {
    if (!token || !hayPermisos()) return;
    if (puedoVer(vistaActual)) return;
    const primera = menuVisible.find((m) => !m.seccion);
    setVistaActual(primera ? primera.clave : vistaInicial(appElegida));
    // menuVisible se recalcula en cada render; va fuera a propósito para
    // no re-disparar esto en bucle.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, vistaActual, appElegida, versionPermisos]);

  // Sale de la intro y deja una entrada en el historial, para que el boton
  // "atras" del navegador regrese a NEXHIDRO.
  const salirDeIntro = (app) => {
    localStorage.setItem('appElegida', app);
    setAppElegida(app);
    setVistaActual(vistaInicial(app));
    window.history.pushState({ nexhidra: app }, '');
    setMostrarIntro(false);
  };

  /* El hash sigue a la pantalla abierta.

     Va con replaceState y no asignando location.hash: asignarlo apila una
     entrada de historial por cada clic del menu, y entonces el boton "atras"
     dejaria de volver a la intro para ir recorriendo pantallas hacia atras
     una por una. */
  useEffect(() => {
    if (mostrarIntro) return;
    const actual = (window.location.hash || '').replace(/^#\/?/, '');
    if (actual === vistaActual) return;
    window.history.replaceState(
      window.history.state, '',
      `${window.location.pathname}${window.location.search}#${vistaActual}`);
  }, [vistaActual, mostrarIntro]);

  // El boton "atras" vuelve a mostrar la intro.
  useEffect(() => {
    const alRetroceder = () => setMostrarIntro(true);
    window.addEventListener('popstate', alRetroceder);
    return () => window.removeEventListener('popstate', alRetroceder);
  }, []);

  const handleLoginSuccess = (newToken, newUserName) => {
    setToken(newToken);
    setNombreUsuario(newUserName);
  };

  const handleLogout = () => {
    localStorage.removeItem('userToken');
    localStorage.removeItem('userName');
    localStorage.removeItem('userGroups');
    localStorage.removeItem('userId');
    localStorage.removeItem('appElegida');
    // De qué padrón salió el token que se acaba de tirar. Dejarla puesta
    // haría que la siguiente sesión arrastrara el origen de la anterior.
    localStorage.removeItem('authOrigen');
    // Los permisos de quien se va no son los del que entre después.
    olvidarPermisos();
    // Es otra credencial, de otro sistema: no sobrevive a quien la conectó.
    olvidarAsistencia();
    setToken(null);
    setNombreUsuario('');
    setMenuPerfilAbierto(false);
    setMostrarIntro(true);   // al cerrar sesión vuelve a la intro NEXHIDRO
  };

  // Navega a la vista Incidentes y solicita abrir un incidente concreto.
  const irAIncidente = (incidenteId, donde) => {
    setIncidenteAbrir(incidenteId);
    // Desde Monitoreos se salta a Hallazgos, no a Incidentes: ahí es donde
    // vive ese registro ahora, y mandar a la otra lista llevaría a una
    // pantalla donde ya no está.
    setVistaActual(donde === 'hallazgos' ? 'hallazgos' : 'lista');
  };

  // Lo mismo para el inventario: desde la tabla de evaluaciones se salta al
  // mapa y se abre esa estructura. El objetivo viaja en estado, no en la URL,
  // porque el visor no tiene rutas propias.
  const irAActivo = (activo) => {
    setActivoAbrir(activo);
    setVistaActual('inv-mapa');
  };

  // 1) Intro NEXHIDRO
  //    PLUVIRA  -> login, menu completo sin Vigilancia
  //    SENTRIA  -> login, solo el menu Vigilancia
  //    HYDROMETRIX -> sale al sistema de riego presurizado
  if (mostrarIntro) {
    return (
      <Nexhidra
        onEntrar={() => salirDeIntro('pluvira')}
        onSentria={() => salirDeIntro('sentria')}
        onCaudixa={() => salirDeIntro('hydrometrix')}
        hrefPluvira="?app=pluvira"
        hrefSentria="?app=sentria"
        hrefCaudixa="?app=hydrometrix"
      />
    );
  }

  // 2) Login
  //
  // `app` NO es opcional aquí: cada app tiene su propio padrón de usuarios y
  // el login llama a un servidor distinto según cuál sea (ver Login.jsx). Sin
  // pasarla, un vigilante de SENTRIA iría contra el padrón de PLUVIRA, donde
  // no existe, y recibiría «usuario o contraseña incorrectos» con sus datos
  // bien escritos.
  if (!token) {
    return <Login onLoginSuccess={handleLoginSuccess} app={appElegida} />;
  }

  // 3) Vistas con el diseño nuevo: se montan a pantalla completa con el rail.
  //    Las que aún no migran siguen con el layout de siempre.
  const propsRail = {
    menu: menuVisible,
    vistaActual,
    onNavegar: setVistaActual,
    usuario: nombreUsuario,
    onLogout: handleLogout,
    app: appElegida,
  };

  if (vistaActual === 'mapa') {
    return <MapaChavimochic {...propsRail} onVerIncidente={irAIncidente} />;
  }

  // ── Módulo Inventario ───────────────────────────────────────────────
  // El visor trae su propio RailGIS: se monta a pantalla completa.
  if (vistaActual === 'inv-mapa') {
    return <MapaInventario {...propsRail} activoAbrir={activoAbrir}
      onActivoAbierto={() => setActivoAbrir(null)} />;
  }

  if (vistaActual === 'inv-campanias') {
    return (
      <div className="maq">
        <RailGIS {...propsRail} />
        <div className="maq-main"><CampaniasInventario irAActivo={irAActivo} /></div>
      </div>
    );
  }

  if (vistaActual === 'inv-altas') {
    return (
      <div className="maq">
        <RailGIS {...propsRail} />
        <div className="maq-main"><MantenedorAltas irAActivo={irAActivo} /></div>
      </div>
    );
  }

  // La lámina trae su propio Rail, como el visor: ocupa la pantalla entera
  // porque el papel A1 no cabe de otra forma.
  if (vistaActual === 'inv-laminas') {
    return <MapaTematico {...propsRail} RailGIS={RailGIS} />;
  }

  if (vistaActual === 'inv-reportes') {
    return (
      <div className="maq">
        <RailGIS {...propsRail} />
        <div className="maq-main"><ReportesInventario /></div>
      </div>
    );
  }

  if (vistaActual === 'maquinaria') {
    return (
      <div className="maq">
        <RailGIS {...propsRail} />
        <div className="maq-main"><Maquinaria irAIncidente={irAIncidente} /></div>
      </div>
    );
  }

  // Partes Diarios reutiliza el layout y el tema de Maquinaria: las dos son
  // vistas de flota, así que comparten MaquinariaGIS.css sin duplicar estilos.
  if (vistaActual === 'partes') {
    return (
      <div className="maq">
        <RailGIS {...propsRail} />
        <div className="maq-main"><Partes irAIncidente={irAIncidente} /></div>
      </div>
    );
  }

  if (vistaActual === 'monitoreos') {
    return (
      <div className="maq">
        <RailGIS {...propsRail} />
        <div className="maq-main">
          <Monitoreos irAIncidente={(id) => irAIncidente(id, 'hallazgos')} />
        </div>
      </div>
    );
  }

  if (vistaActual === 'equipos') {
    return (
      <div className="maq">
        <RailGIS {...propsRail} />
        <div className="maq-main"><EquiposEnlazados /></div>
      </div>
    );
  }

  if (vistaActual === 'asistencia') {
    return (
      <div className="maq">
        <RailGIS {...propsRail} />
        <div className="maq-main"><AsistenciaArea /></div>
      </div>
    );
  }

  /* LAS DOS PANTALLAS DE SENTRIA VAN EN EL MISMO ARMAZON, y es el rail.
   *
   * Antes Vigilancia caía en la barra lateral genérica —la de «MENÚ
   * PRINCIPAL», sin logo— y Usuarios en el rail de NEXHYDRO. Pasar de una a
   * otra cambiaba el marco entero y parecían dos aplicaciones.
   *
   * Se unifican en el rail y no al revés porque el rail enseña de qué módulo
   * son las pantallas que estás viendo: con tres módulos en la misma web
   * -PLUVIRA, SENTRIA, HYDROMETRIX- un menú que no lo dice obliga a
   * recordarlo. El logo sale solo: cuando el menú filtrado no declara
   * secciones, RailGIS rotula el módulo activo. */
  /* HYDROMETRIX, en el rail como los demás módulos. */
  if (vistaActual === 'distribucion' || vistaActual === 'calidad-agua') {
    return (
      <div className="maq">
        <RailGIS {...propsRail} />
        <div className="maq-main"><Hydrometrix vista={vistaActual} /></div>
      </div>
    );
  }

  if (vistaActual === 'vigilancia' || vistaActual === 'usuarios-sentria') {
    return (
      <div className="maq">
        <RailGIS {...propsRail} />
        <div className="maq-main">
          {vistaActual === 'vigilancia' && <Vigilancia />}
          {/* Mismo contrato, otro servidor. `apiEquipos={null}` no es «no
              tengo permiso»: SENTRIA no ata cuentas a celulares, así que
              esas columnas no existen aquí. */}
          {vistaActual === 'usuarios-sentria' && (
            <EquiposEnlazados
              apiUsuarios="/vigapi/mobile/users/"
              apiEquipos={null}
              sistema="SENTRIA"
            />
          )}
        </div>
      </div>
    );
  }

  if (vistaActual === 'proyectos') {
    return (
      <div className="maq">
        <RailGIS {...propsRail} />
        <div className="maq-main"><Proyectos /></div>
      </div>
    );
  }

  if (vistaActual === 'actividades') {
    return (
      <div className="maq">
        <RailGIS {...propsRail} />
        <div className="maq-main"><Actividades /></div>
      </div>
    );
  }

  // Avance de Obra comparte el layout de Maquinaria/Partes: es una vista de
  // tablero, de ancho completo, y el tema ya esta en MaquinariaGIS.css.
  if (vistaActual === 'obra' || vistaActual === 'reporte-obra'
      || vistaActual === 'rendicion') {
    return (
      <div className="maq">
        <RailGIS {...propsRail} />
        <div className="maq-main">
          {vistaActual === 'obra' && <AvanceObra />}
          {vistaActual === 'reporte-obra' && <ReporteConvenio />}
          {vistaActual === 'rendicion' && <RendicionPetroleo />}
        </div>
      </div>
    );
  }

  if (vistaActual === 'reportes') {
    return (
      <div className="rep">
        <RailGIS {...propsRail} />
        <div className="rep-main"><Reportes /></div>
      </div>
    );
  }

  if (vistaActual === 'estadisticas') {
    return (
      <div className="est">
        <RailGIS {...propsRail} />
        <div className="est-main"><Estadisticas /></div>
      </div>
    );
  }

  // Los hallazgos usan la MISMA pantalla que los incidentes: se gestionan
  // igual, y duplicar mil líneas de costeo sería firmar que un día el de un
  // lado tenga una corrección que el otro no.
  if (vistaActual === 'hallazgos') {
    return (
      <div className="inc">
        <RailGIS {...propsRail} />
        <div className="inc-main">
          <Incidentes
            fuente="hallazgos"
            incidenteAbrir={incidenteAbrir}
            onIncidenteAbierto={() => setIncidenteAbrir(null)}
          />
        </div>
      </div>
    );
  }

  if (vistaActual === 'lista') {
    // Incidentes no se modifica: se envuelve y el tema lo aplica IncidentesGIS.css
    return (
      <div className="inc">
        <RailGIS {...propsRail} />
        <div className="inc-main">
          <Incidentes
            incidenteAbrir={incidenteAbrir}
            onIncidenteAbierto={() => setIncidenteAbrir(null)}
          />
        </div>
      </div>
    );
  }

  return (
    <div className="tbl-layout">

      <aside className={`tbl-sidebar ${menuLateralAbierto ? 'expanded' : 'collapsed'}`}>
        <div className="tbl-sidebar-header">
          <div className="tbl-brand" style={{ width: '100%', paddingLeft: '18px' }}>
            <img src={logo} alt="JURP" className="tbl-brand-img" style={{ height: '42px' }} />
          </div>
        </div>

        <ul className="tbl-nav">
          <li className="tbl-nav-label">{menuLateralAbierto ? 'Menú Principal' : '...'}</li>

          {menuVisible.map((m) => (
            <li
              key={m.clave}
              className={`tbl-nav-item ${vistaActual === m.clave ? 'active' : ''}`}
              onClick={() => setVistaActual(m.clave)}
            >
              <div className="tbl-nav-link">
                <span className="tbl-nav-icon">{m.icono}</span>
                {menuLateralAbierto && <span className="tbl-nav-title">{m.titulo}</span>}
              </div>
            </li>
          ))}
        </ul>
      </aside>
      <div className="tbl-main-content">
        <header className="tbl-header">
          <div className="tbl-header-left">
            <button className="tbl-btn-menu" onClick={() => setMenuLateralAbierto(!menuLateralAbierto)}>
              <FaBars />
            </button>
            <h1 className="tbl-header-title d-none-mobile">Sistema Integrado de Monitoreo</h1>
          </div>
          <div className="tbl-header-right">
            <div className="tbl-dropdown">
              <div className="tbl-user-menu" onClick={() => setMenuPerfilAbierto(!menuPerfilAbierto)}>
                <FaUserCircle size={32} color="#ffffff" />
                <div className="tbl-user-info d-none-mobile">
                  <span className="tbl-user-name">{nombreUsuario}</span>
                  <span className="tbl-user-role">Administrador</span>
                </div>
              </div>

              {menuPerfilAbierto && (
                <div className="tbl-dropdown-menu">
                  <div className="tbl-dropdown-item text-danger" onClick={handleLogout}>
                    <FaSignOutAlt className="tbl-dropdown-icon" /> Cerrar Sesión
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>
        <div className="tbl-page-content">
          {vistaActual === 'mapa' && <MapaChavimochic />}
          {vistaActual === 'lista' && (
            <Incidentes
              incidenteAbrir={incidenteAbrir}
              onIncidenteAbierto={() => setIncidenteAbrir(null)}
            />
          )}
          {/* Vigilancia y Usuarios no están aquí: las dos pantallas de
              SENTRIA se devuelven arriba, en el armazón del rail. */}
          {vistaActual === 'estadisticas' && <Estadisticas />}
          {vistaActual === 'reportes' && <Reportes />}
          {vistaActual === 'maquinaria' && <Maquinaria irAIncidente={irAIncidente} />}
          {vistaActual === 'partes' && <Partes irAIncidente={irAIncidente} />}
          {vistaActual === 'actividades' && <Actividades />}
          {vistaActual === 'obra' && <AvanceObra />}
          {vistaActual === 'inv-reportes' && <ReportesInventario />}
        </div>
      </div>
    </div>
  );
}

export default App;