/*
 * Who the Dashboard belongs to: the few names the page must write itself. They come with the data
 * (`proprietaire`, core/owner.py), never from the code, so that the same page serves someone else.
 * Exports (globals): RK_OWNER, rkOwnerJob, rkOwnerClubIn, rkWordPattern.
 */

/** @type {PageOwner} what the data say of the owner, over neutral defaults */
const RK_OWNER = (() => {
  /* put there by the template, before this file runs */
  const told = globalThis.__rkOwner || {};
  return {
    prenom: 'toi',
    nom: '',
    ville: '',
    compte: 'owner',
    prefixe_mac: 'local.dashboard',
    marques: [],
    reglages: '',
    ...told,
    serveur: { ssh: 'serveur', depots: '', icones: {}, ...told.serveur },
    banques: { service: '', placements: '', site_placements: '', site_pret: '', ...told.banques },
    voiture: { modele: '', marque: '', site_credit: '', garantie: '', ...told.voiture },
    club: { nom: '', ville: '', mots: [], site: '', photo: '', ...told.club },
  };
})();

/**
 * The full name of one of the Mac's jobs, whose prefix is the owner's.
 *
 * @param {string} name - « home-relay »
 * @returns {string}
 */
function rkOwnerJob(name) {
  return RK_OWNER.prefixe_mac + '.' + name;
}

/**
 * Whether a text names the followed club, by whole words.
 *
 * @param {string} text
 * @returns {boolean}
 */
function rkOwnerClubIn(text) {
  return rkWordPattern(RK_OWNER.club.mots).test(String(text || '').toLowerCase());
}

/**
 * A pattern that finds one of these names in a lower-case text, as a whole word; it finds nothing
 * when no name is given.
 *
 * @param {Array<string>} names
 * @returns {RegExp}
 */
function rkWordPattern(names) {
  const escaped = names
    .filter(Boolean)
    .map((name) => name.toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  return escaped.length ? new RegExp('\\b(?:' + escaped.join('|') + ')\\b') : /(?!)/;
}
