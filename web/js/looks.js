/** The colour and the pictogram of each thing the dashboard shows, the same in every screen. */

import { kit, ui } from './ui.js';

const LOOKS = {
  ai: { halo: 'lecture', mark: 'sparkles' },
  calendar: { halo: 'agenda', mark: 'agenda' },
  mail: { halo: 'rappels', mark: 'mail' },
  bank: { halo: 'budget', mark: 'budget' },
  wealth: { halo: 'budget', mark: 'patrimoine' },
  weather: { halo: 'meteo', mark: 'meteo' },
  news: { halo: 'artistes', mark: 'actu' },
  health: { halo: 'sante', mark: 'sante' },
  treatment: { halo: 'traitement', mark: 'rk-pilule' },
  medical: { halo: 'dossier', mark: 'rk-stetho' },
  notes: { halo: 'notes', mark: 'notes' },
  files: { halo: 'fichiers', mark: 'papiers' },
  home: { halo: 'reglages', mark: 'accueil' },
  car: { halo: 'voiture', mark: 'voiture' },
  groceries: { halo: 'courses', mark: 'courses' },
  music: { halo: 'musique', mark: 'musique' },
  notify: { halo: 'taches', mark: 'notifications' },
};
const OTHER = { halo: 'reglages', mark: 'prise' };

export const lookOf = (capability) => LOOKS[capability] || OTHER;

/** The logo of a service, else the pictogram of what it gives. */
export function pictureOf(item) {
  const isShown = kit().profile.logos && item.domain;
  if (isShown) return { picture: ui().rkImg(item.domain), logo: true };
  return { picture: lookOf(item.capability).mark };
}

/** The logo of a brand alone, for a square or the top of a sheet; the pictogram of what it brings when it has none. */
export function logoOf(brand, capability) {
  const { mark } = lookOf(capability);
  return ui().rkLogo(brand.domain || 'data:,', brand.name, 'kit-logo', mark);
}

/** The pictogram at the top of a sheet, in the round frame of the lists. */
export function sheetPicture(capability) {
  const frame = document.createElement('i');
  frame.className = 'rk-li-pic';
  frame.append(ui().createIcon(lookOf(capability).mark));
  return frame;
}
