const RK_OWNER = (() => {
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
    voiture: { modele: '', marque: '', site_credit: '', ...told.voiture },
    club: { nom: '', ville: '', mots: [], site: '', photo: '', ...told.club },
  };
})();
function rkOwnerJob(name) {
  return RK_OWNER.prefixe_mac + '.' + name;
}
function rkOwnerClubIn(text) {
  return rkWordPattern(RK_OWNER.club.mots).test(String(text || '').toLowerCase());
}
function rkWordPattern(names) {
  const escaped = names
    .filter(Boolean)
    .map((name) => name.toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  return escaped.length ? new RegExp('\\b(?:' + escaped.join('|') + ')\\b') : /(?!)/;
}
