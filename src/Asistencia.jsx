/**
 * Asistencia dentro de PLUVIRA: lo del día y las zonas donde se marca.
 *
 * Dos pestañas y no dos entradas de menú porque son el mismo trabajo visto
 * desde dos lados: quién marcó hoy, y dónde puede marcar cada quien. Quien
 * mira lo primero acaba abriendo lo segundo en cuanto algo no cuadra.
 *
 * El motor sigue siendo el sistema de asistencia —ventanas horarias,
 * tolerancias, turnos y la validación de cada marcación—; aquí están las
 * pantallas, que es lo que la gente de JURP necesita sin salir de NEXHYDRO.
 */
import { useState } from 'react';
import {
  FaFileAlt, FaMapMarkedAlt, FaUserClock, FaUsersCog,
} from 'react-icons/fa';
import AsistenciaArea from './AsistenciaArea';
import AsistenciaPersonal from './AsistenciaPersonal';
import AsistenciaReportes from './AsistenciaReportes';
import AsistenciaZonas from './AsistenciaZonas';
import './Asistencia.css';

const PESTANAS = [
  { clave: 'hoy', titulo: 'Asistencia del día', icono: <FaUserClock /> },
  { clave: 'reportes', titulo: 'Reportes', icono: <FaFileAlt /> },
  { clave: 'zonas', titulo: 'Zonas de marcación', icono: <FaMapMarkedAlt /> },
  { clave: 'personal', titulo: 'Personal', icono: <FaUsersCog /> },
];

const VISTAS = {
  hoy: AsistenciaArea,
  reportes: AsistenciaReportes,
  zonas: AsistenciaZonas,
  personal: AsistenciaPersonal,
};

export default function Asistencia() {
  const [cual, setCual] = useState('hoy');
  return (
    <div className="asis-marco">
      <nav className="asis-pestanas">
        {PESTANAS.map((p) => (
          <button key={p.clave} className={cual === p.clave ? 'activa' : ''}
            onClick={() => setCual(p.clave)}>
            {p.icono} {p.titulo}
          </button>
        ))}
      </nav>
      <div className="asis-cuerpo">
        {(() => { const Vista = VISTAS[cual] || AsistenciaArea; return <Vista />; })()}
      </div>
    </div>
  );
}
