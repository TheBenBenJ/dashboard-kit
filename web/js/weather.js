/** The sky of a WMO weather code, as a pictogram and a word. */

import { icon } from './dom.js';

const CLOUD = 'M7 19a5 5 0 0 1-.6-9.96A6.5 6.5 0 0 1 18.9 10.6 4.25 4.25 0 0 1 18 19Z';
const HIGH_CLOUD = 'M7 15a4.5 4.5 0 0 1-.5-8.97A6 6 0 0 1 18 7.4 3.9 3.9 0 0 1 17.6 15Z';
const RAYS =
  'M11 1h2v3h-2zM11 20h2v3h-2zM1 11h3v2H1zM20 11h3v2h-3zM4.2 5.6l1.4-1.4 2.1 2.1-1.4 1.4zM16.3 17.7l1.4-1.4 2.1 2.1-1.4 1.4zM4.2 18.4l2.1-2.1 1.4 1.4-2.1 2.1zM16.3 6.3l2.1-2.1 1.4 1.4-2.1 2.1z';

const SKIES = {
  sun: ['Soleil', `M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10Z${RAYS}`],
  mixed: [
    'Éclaircies',
    `${CLOUD}M8 2a4.5 4.5 0 0 0-4.4 5.5A7 7 0 0 1 7 7.1 8 8 0 0 1 12.2 4.6 4.5 4.5 0 0 0 8 2Z`,
  ],
  cloud: ['Nuages', CLOUD],
  fog: ['Brouillard', 'M4 7h16v2H4zM2 11h20v2H2zM4 15h16v2H4z'],
  rain: [
    'Pluie',
    `${HIGH_CLOUD}M8 17l1.7.6-1.5 4.4-1.7-.6zM12.6 17l1.7.6-1.5 4.4-1.7-.6zM17.2 17l1.7.6-1.5 4.4-1.7-.6z`,
  ],
  snow: [
    'Neige',
    `${HIGH_CLOUD}M8 17.5a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3ZM12.5 19.5a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3ZM17 17.5a1.5 1.5 0 1 1 0 3 1.5 1.5 0 0 1 0-3Z`,
  ],
  storm: ['Orage', `${HIGH_CLOUD}M13 16h-3l-2 4h2.6l-1 3.5L14 19h-2.4z`],
};

/** WMO codes: 0-1 clear, 2 partly cloudy, 3 overcast, 45-48 fog, 71-77 and 85-86 snow, 95+ storm, the rest rain. */
function skyOf(code) {
  if (code <= 1) return SKIES.sun;
  if (code === 2) return SKIES.mixed;
  if (code === 3) return SKIES.cloud;
  if (code < 51) return SKIES.fog;
  if (code >= 95) return SKIES.storm;
  return (code >= 71 && code <= 77) || code === 85 || code === 86 ? SKIES.snow : SKIES.rain;
}

/** The pictogram; the sun keeps its colour, the clouds stay grey. */
export function skyIcon(code) {
  const drawing = icon(skyOf(code)[1], skyOf(code)[0]);
  if (skyOf(code) === SKIES.sun || skyOf(code) === SKIES.mixed) drawing.classList.add('warm');
  return drawing;
}

export const skyName = (code) => skyOf(code)[0];
