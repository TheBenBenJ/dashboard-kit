/*
 * Brand logos: registries that turn a text into a domain, and the components that draw the logo.
 * The logo comes from Google's favicon service; a registry row may give a direct https URL instead,
 * for a brand the service does not know (L&G). Exports (globals): rkResolveBrand,
 * rkResolveMerchant, rkResolveClub, rkExtractDomain, rkRenderBrandIcon, rkImg, rkRowPicture,
 * rkLogo, rkApplyBrandBadge, rkRenderCrest. Depends on `el` (core/00-dom-utils.js).
 */

const FAVICON_SERVICE = 'https://www.google.com/s2/favicons?domain=';
const FAVICON_SIZE_PX = 128;
const NO_IMAGE = 'data:,';
// an unknown domain gets a generic 16 px icon from the favicon service: a failed load
const GENERIC_FAVICON_MAX_WIDTH_PX = 16;

/** @type {Array<BrandRow>} brands, banks, carriers and services named in the page's texts */
const RK_BRANDS = [
  ...RK_OWNER.marques.map(({ mot, site }) => ({ pattern: rkWordPattern([mot]), domain: site })),
  { pattern: rkWordPattern([RK_OWNER.club.nom]), domain: RK_OWNER.club.site },
  { pattern: /fortuneo/, domain: 'fortuneo.fr' },
  { pattern: /chronofresh/, domain: 'chronofresh.fr' },
  { pattern: /chronopost/, domain: 'chronopost.fr' },
  { pattern: /colissimo/, domain: 'colissimo.fr' },
  { pattern: /\bla poste\b/, domain: 'laposte.fr' },
  { pattern: /mondial relay/, domain: 'mondialrelay.fr' },
  { pattern: /\bdpd\b/, domain: 'dpd.fr' },
  { pattern: /\bups\b/, domain: 'ups.com' },
  { pattern: /\bdhl\b/, domain: 'dhl.com' },
  { pattern: /relais colis/, domain: 'relaiscolis.com' },
  { pattern: /linkedin/, domain: 'linkedin.com' },
  { pattern: /hello ?fresh/, domain: 'hellofresh.fr' },
  { pattern: /prep ?my ?meal/, domain: 'www.prepmymeal.fr' },
  { pattern: /carrefour|(?:le|du|commander le|commande) drive\b|^drive\b/, domain: 'carrefour.fr' },
  { pattern: /uber ?eats/, domain: 'ubereats.com' },
  { pattern: /\buber\b/, domain: 'uber.com' },
  { pattern: /deliveroo/, domain: 'deliveroo.fr' },
  { pattern: /just ?eat/, domain: 'just-eat.fr' },
  { pattern: /amazon/, domain: 'amazon.fr' },
  { pattern: /cr[ée]dit mutuel|\bcmb\b/, domain: 'creditmutuel.fr' },
  { pattern: /\bn26\b/, domain: 'n26.com' },
  { pattern: /bankin/, domain: 'bankin.com' },
  { pattern: /boursobank|boursorama/, domain: 'boursobank.com' },
  { pattern: /\bbunq\b/, domain: 'bunq.com' },
  { pattern: /revolut/, domain: 'revolut.com' },
  { pattern: /paypal/, domain: 'paypal.com' },
  { pattern: /lydia/, domain: 'lydia-app.com' },
  { pattern: /urssaf/, domain: 'urssaf.fr' },
  { pattern: /\bimp[ôo]ts?\b|dgfip/, domain: 'impots.gouv.fr' },
  { pattern: /direct assurance/, domain: 'direct-assurance.fr' },
  {
    pattern: /\(mma\)|\bmma (?:iard|vie|assurances?)\b|\bassurances? mma\b|^mma$/,
    domain: 'espace-client.mma.fr',
  },
  { pattern: /generali/, domain: 'generali.fr' },
  { pattern: /groupama/, domain: 'groupama.fr' },
  { pattern: /\balan\b/, domain: 'alan.com' },
  { pattern: /\baxa\b/, domain: 'axa.fr' },
  { pattern: /\bmaif\b/, domain: 'maif.fr' },
  { pattern: /\bmacif\b/, domain: 'macif.fr' },
  { pattern: /allianz/, domain: 'allianz.fr' },
  { pattern: /\bsosh\b/, domain: 'sosh.fr' },
  { pattern: /\bedf\b/, domain: 'www.edf.fr' },
  { pattern: /mobilize|\bdiac\b/, domain: 'mobilize.fr' },
  { pattern: /sofinco|ca consumer finance/, domain: 'sofinco.fr' },
  { pattern: /best ?of ?gym/, domain: 'bestofgym.com' },
  { pattern: /engie/, domain: 'engie.fr' },
  { pattern: /totalenergies/, domain: 'totalenergies.fr' },
  { pattern: /free-?work/, domain: 'free-work.com' },
  { pattern: /\bmalt\b/, domain: 'malt.fr' },
  { pattern: /tiime/, domain: 'tiime.fr' },
  { pattern: /qonto/, domain: 'qonto.com' },
  { pattern: /lemon ?squeezy/, domain: 'lemonsqueezy.com' },
  { pattern: /gocardless/, domain: 'gocardless.com' },
  { pattern: /\borus\b/, domain: 'orus.eu' },
  { pattern: /strava/, domain: 'strava.com' },
  { pattern: /garmin/, domain: 'garmin.com' },
  { pattern: /github/, domain: 'github.com' },
  { pattern: /meta for business|facebook/, domain: 'facebook.com' },
  { pattern: /instagram/, domain: 'instagram.com' },
  { pattern: /whatsapp/, domain: 'whatsapp.com' },
  { pattern: /netflix/, domain: 'netflix.com' },
  { pattern: /spotify/, domain: 'spotify.com' },
  { pattern: /disney/, domain: 'disneyplus.com' },
  { pattern: /canal\+/, domain: 'canalplus.com' },
  { pattern: /deezer/, domain: 'deezer.com' },
  { pattern: /youtube/, domain: 'youtube.com' },
  { pattern: /ligue ?1 ?\+/, domain: 'ligue1.fr' },
  { pattern: /doctolib/, domain: 'doctolib.fr' },
  { pattern: /\bameli\b/, domain: 'ameli.fr' },
  { pattern: /point vision/, domain: 'pointvision.com' },
  { pattern: /\bsncf\b|ouigo/, domain: 'sncf-connect.com' },
  { pattern: /airbnb/, domain: 'airbnb.fr' },
  { pattern: /booking/, domain: 'booking.com' },
  { pattern: /blablacar/, domain: 'blablacar.fr' },
  { pattern: /getyourguide/, domain: 'getyourguide.com' },
  { pattern: /maisons du monde/, domain: 'maisonsdumonde.com' },
  { pattern: /\bikea\b/, domain: 'ikea.com' },
  { pattern: /leroy merlin/, domain: 'leroymerlin.fr' },
  { pattern: /decathlon/, domain: 'decathlon.fr' },
  { pattern: /\bfnac\b/, domain: 'fnac.com' },
  { pattern: /darty/, domain: 'darty.com' },
  { pattern: /cdiscount/, domain: 'cdiscount.com' },
  { pattern: /leboncoin/, domain: 'leboncoin.fr' },
  { pattern: /vinted/, domain: 'vinted.fr' },
  { pattern: /betclic/, domain: 'betclic.fr' },
  { pattern: /winamax/, domain: 'winamax.fr' },
  { pattern: /pinnacle/, domain: 'pinnacle.com' },
  { pattern: /unibet/, domain: 'unibet.fr' },
  { pattern: /mon petit prono|\bmpg\b/, domain: 'mpg.football' },
  { pattern: /runpod/, domain: 'runpod.io' },
  { pattern: /anthropic|\bclaude\b/, domain: 'claude.ai' },
  { pattern: /openai|chatgpt/, domain: 'openai.com' },
  { pattern: /meilleursagents/, domain: 'meilleursagents.com' },
  { pattern: /amundi/, domain: 'amundi.fr' },
  { pattern: /wisdomtree/, domain: 'wisdomtree.eu' },
  { pattern: /\bl&g\b|legal ?& ?general/, domain: 'https://www.landg.com/favicon.ico' },
  { pattern: /bitcoin/, domain: 'bitcoin.org' },
  { pattern: /ethereum/, domain: 'ethereum.org' },
  { pattern: /chainlink/, domain: 'chain.link' },
  { pattern: /\brender\b/, domain: 'rendernetwork.com' },
  { pattern: /solana/, domain: 'solana.com' },
  { pattern: /nvidia/, domain: 'nvidia.com' },
  { pattern: /peugeot/, domain: 'peugeot.fr' },
  { pattern: /renault/, domain: 'renault.fr' },
  { pattern: /tesla/, domain: 'tesla.com' },
  { pattern: /basic-?fit/, domain: 'basic-fit.com' },
  { pattern: /fitness park/, domain: 'fitnesspark.fr' },
  { pattern: /\blidl\b/, domain: 'lidl.fr' },
  { pattern: /leclerc/, domain: 'e.leclerc' },
  { pattern: /auchan/, domain: 'auchan.fr' },
  { pattern: /intermarch[ée]/, domain: 'intermarche.com' },
  { pattern: /picard/, domain: 'picard.fr' },
  { pattern: /france travail|p[ôo]le emploi/, domain: 'francetravail.fr' },
  { pattern: /\bcaf\b/, domain: 'caf.fr' },
  { pattern: /tailscale/, domain: 'tailscale.com' },
];
/** @type {Array<BrandRow>} sports competitions, for headers and blurred backdrops */
const RK_COMPETITIONS = [
  { pattern: /ligue 1/, domain: 'ligue1.com' },
  { pattern: /formule 1|formula 1|\bf1\b|grand prix|\bgp\b/, domain: 'formula1.com' },
  {
    pattern: /coupe du monde|world cup/,
    domain: 'https://a.espncdn.com/i/leaguelogos/soccer/500/4.png',
  },
  { pattern: /\bfifa\b/, domain: 'fifa.com' },
  {
    pattern: /ligue des champions|champions league/,
    domain: 'https://a.espncdn.com/i/leaguelogos/soccer/500/2.png',
  },
  {
    pattern: /ligue europa|europa league/,
    domain: 'https://a.espncdn.com/i/leaguelogos/soccer/500/2310.png',
  },
  {
    pattern: /conf[ée]rence/,
    domain: 'https://a.espncdn.com/i/leaguelogos/soccer/500/20296.png',
  },
  {
    pattern: /ligue des nations|nations league/,
    domain: 'https://a.espncdn.com/i/leaguelogos/soccer/500/2395.png',
  },
  {
    pattern: /\beuro\b|championnat d['’]europe/,
    domain: 'https://a.espncdn.com/i/leaguelogos/soccer/500/74.png',
  },
  { pattern: /\buefa\b/, domain: 'uefa.com' },
  {
    pattern: /coupe de france/,
    domain: 'https://upload.wikimedia.org/wikipedia/fr/9/96/Logo_Coupe_France_Football_-_2025.svg',
  },
  { pattern: /[ée]quipe de france|\bbleus?\b|\bfff\b/, domain: 'fff.fr' },
  { pattern: /premier league/, domain: 'premierleague.com' },
  { pattern: /\bliga\b|laliga/, domain: 'laliga.com' },
  { pattern: /serie a/, domain: 'legaseriea.it' },
  { pattern: /bundesliga/, domain: 'bundesliga.com' },
  { pattern: /\bufc\b/, domain: 'ufc.com' },
  { pattern: /\bpfl\b/, domain: 'pflmma.com' },
  { pattern: /\bmotogp\b/, domain: 'motogp.com' },
  { pattern: /\bnba\b/, domain: 'nba.com' },
  { pattern: /roland[\s-]*garros/, domain: 'rolandgarros.com' },
  { pattern: /\btop 14\b/, domain: 'top14.lnr.fr' },
];
/** @type {Array<BrandRow>} football clubs, for the crests */
const RK_SPORTS_CLUBS = [
  { pattern: /paris[\s-]*(sg|saint[\s-]*germain)|\bpsg\b/, domain: 'psg.fr' },
  { pattern: /paris fc/, domain: 'parisfc.fr' },
  { pattern: /\brennes\b|rennais/, domain: 'staderennais.com' },
  {
    pattern: /\bsabl[ée](?:\s|$|-)/,
    domain: 'https://s2.static-footeo.com/100/uploads/sable-fc/logo__76jowmvmd.png',
  },
  { pattern: /strasbourg/, domain: 'rcstrasbourgalsace.fr' },
  { pattern: /marseille|^om$/, domain: 'om.fr' },
  { pattern: /\blyon\b|^ol$/, domain: 'ol.fr' },
  { pattern: /monaco/, domain: 'asmonaco.com' },
  { pattern: /\blille\b|losc/, domain: 'losc.fr' },
  { pattern: /\blens\b/, domain: 'rclens.fr' },
  { pattern: /\bnice\b/, domain: 'ogcnice.com' },
  { pattern: /nantes/, domain: 'fcnantes.com' },
  { pattern: /brest/, domain: 'sb29.bzh' },
  { pattern: /toulouse/, domain: 'toulousefc.com' },
  { pattern: /lorient/, domain: 'fclweb.fr' },
  { pattern: /angers/, domain: 'angers-sco.fr' },
  { pattern: /auxerre/, domain: 'aja.fr' },
  { pattern: /le havre/, domain: 'hac-foot.com' },
  { pattern: /\bmetz\b/, domain: 'fcmetz.com' },
  { pattern: /le mans/, domain: 'lemansfc.fr' },
  { pattern: /troyes/, domain: 'estac.fr' },
  { pattern: /saint[\s-]*[ée]tienne/, domain: 'asse.fr' },
  { pattern: /montpellier/, domain: 'mhscfoot.com' },
  { pattern: /\breims\b/, domain: 'stade-de-reims.com' },
  { pattern: /juventus/, domain: 'juventus.com' },
  { pattern: /real madrid/, domain: 'realmadrid.com' },
  { pattern: /barcelon/, domain: 'fcbarcelona.com' },
  { pattern: /liverpool/, domain: 'liverpoolfc.com' },
  { pattern: /arsenal/, domain: 'arsenal.com' },
  { pattern: /chelsea/, domain: 'chelseafc.com' },
  { pattern: /manchester city/, domain: 'mancity.com' },
  { pattern: /manchester united/, domain: 'manutd.com' },
  { pattern: /tottenham/, domain: 'tottenhamhotspur.com' },
  { pattern: /bayern/, domain: 'fcbayern.com' },
  { pattern: /dortmund/, domain: 'bvb.de' },
  { pattern: /\binter\b/, domain: 'inter.it' },
  { pattern: /\bmilan\b/, domain: 'acmilan.com' },
  { pattern: /aston villa/, domain: 'avfc.co.uk' },
  { pattern: /everton/, domain: 'evertonfc.com' },
  { pattern: /newcastle/, domain: 'nufc.co.uk' },
];

/**
 * Bankin' expense merchants: kept apart from RK_BRANDS, which runs on all the page's text where
 * "action" or "total" would be false positives.
 * @type {Array<BrandRow>}
 */
const RK_MERCHANTS = [
  { pattern: /intersport/, domain: 'intersport.fr' },
  { pattern: /\bboul(?:angerie|\.)? ?ange\b/, domain: 'boulangerie-ange.fr' },
  { pattern: /rise fest/, domain: 'rise-festival.com' },
  { pattern: /douch.?auto/, domain: 'douch-auto.fr' },
  { pattern: /\bexpan\b|\b(super|hyper|march[ée]|syst[èe]me) u\b/, domain: 'magasins-u.com' },
  { pattern: /\bpmu\b/, domain: 'pmu.fr' },
  { pattern: /parions/, domain: 'parionssport.fdj.fr' },
  { pattern: /pokerstars/, domain: 'pokerstars.fr' },
  { pattern: /\bapple\b/, domain: 'apple.com' },
  { pattern: /\bgoogle\b/, domain: 'google.com' },
  { pattern: /monoprix/, domain: 'monoprix.fr' },
  { pattern: /franprix/, domain: 'franprix.fr' },
  { pattern: /\baldi\b/, domain: 'aldi.fr' },
  { pattern: /\bnetto\b/, domain: 'netto.fr' },
  { pattern: /grand frais/, domain: 'grandfrais.com' },
  { pattern: /\baction\b/, domain: 'action.com' },
  { pattern: /sephora/, domain: 'sephora.fr' },
  { pattern: /\bzara\b/, domain: 'zara.com' },
  { pattern: /\bh ?& ?m\b/, domain: 'hm.com' },
  { pattern: /kiabi/, domain: 'kiabi.fr' },
  { pattern: /\bboulanger\b/, domain: 'boulanger.com' },
  { pattern: /mc ?donald/, domain: 'mcdonalds.fr' },
  { pattern: /burger king/, domain: 'burgerking.fr' },
  { pattern: /\bkfc\b/, domain: 'kfc.fr' },
  { pattern: /starbucks/, domain: 'starbucks.fr' },
  { pattern: /\btotal\b/, domain: 'totalenergies.fr' },
  { pattern: /\bshell\b/, domain: 'shell.fr' },
];

/**
 * The domain of the first registry row whose pattern matches the text.
 *
 * @param {Array<BrandRow>} registry
 * @param {*} text - anything; compared lower-cased
 * @returns {string|null}
 */
function rkMatchRegistry(registry, text) {
  const lower = String(text || '').toLowerCase();
  if (!lower) return null;
  const row = registry.find((entry) => entry.pattern.test(lower));
  return row ? row.domain : null;
}

/**
 * The domain of the first sports competition named in a text, for headers and blurred backdrops.
 *
 * @param {*} text - competition name or heading
 * @returns {string|null}
 */
function rkResolveCompetition(text) {
  return rkMatchRegistry(RK_COMPETITIONS, text);
}

/**
 * The domain of a football club, so that a team's initials can give way to its crest.
 *
 * @param {*} name - a club name
 * @returns {string|null} the club's domain
 */
function rkResolveClub(name) {
  return rkMatchRegistry(RK_SPORTS_CLUBS, String(name || '').trim());
}

/**
 * The crest image of a club whose data gives its own address (no brand lookup, no favicon).
 *
 * @param {string} url - an https address of the crest
 * @returns {HTMLImageElement}
 */
function buildCrestImage(url) {
  const image = el('img');
  image.alt = '';
  image.decoding = 'async';
  image.src = url;
  return image;
}

/**
 * Replaces the content of a badge (a team's initials) with the club's crest, from the given URL or
 * else from the registry. The initials come back if the crest fails to load.
 *
 * @param {HTMLElement} badge
 * @param {string} name - the club name, also the badge's title
 * @param {string} [url] - the crest's own address, when the data has it
 */
function rkRenderCrest(badge, name, url) {
  const clubDomain = url ? null : rkResolveClub(name);
  if (!url && !clubDomain) return;
  const initials = badge.textContent;
  const background = badge.style.background;
  const crest = url ? buildCrestImage(url) : rkImg(clubDomain);
  badge.textContent = '';
  badge.style.background = '';
  badge.classList.add('rk-club');
  crest.onerror = () => {
    badge.classList.remove('rk-club');
    badge.textContent = initials;
    badge.style.background = background;
  };
  badge.appendChild(crest);
  badge.title = name;
}

/**
 * The domain of a Bankin' expense's merchant, looked up in its own registry so that the page's
 * other texts never match a merchant by mistake.
 *
 * @param {*} text - an expense label
 * @returns {string|null} the merchant's domain
 */
function rkResolveMerchant(text) {
  return rkMatchRegistry(RK_MERCHANTS, text);
}

/**
 * The domain of the first brand named in a text, so that any line of the page can show a logo
 * instead of a generic pictogram.
 *
 * @param {*} text - any text of the page
 * @returns {string|null} the brand's domain
 */
function rkResolveBrand(text) {
  return rkMatchRegistry(RK_BRANDS, text);
}

/**
 * The domain of an item's logo: its sender's brand, else its own domain, else the brand named in
 * its title or meta line.
 *
 * @param {{expediteur?: string, domaine?: string, titre?: string, meta?: string}} item - a page
 *   item (wire keys)
 * @returns {string|null}
 */
function rkExtractDomain(item) {
  const sender = item.expediteur;
  const ownDomain = item.domaine;
  const headline = (item.titre || '') + ' ' + (item.meta || '');
  return rkResolveBrand(sender) || ownDomain || rkResolveBrand(headline) || null;
}

/**
 * The brand glows `rkPaintGlow` can lay behind a card: already blurred transparent images, made by
 * the `card-backdrop` skill. `ink` glows are masks filled with the text colour, for logos without
 * a colour of their own.
 * @type {Record<string, {image: string, ink?: boolean}>}
 */
const RK_GLOWS = {
  strava: { image: 'data:image/webp;base64,__STRAVA_GLOW_BASE64__' },
  'apple-health': { image: 'data:image/webp;base64,__APPLE_HEALTH_GLOW_BASE64__' },
  // Subjects without a brand, drawn as a plain shape: a flame, an activity ring, a cross.
  effort: { image: 'data:image/webp;base64,__EFFORT_GLOW_BASE64__' },
  steps: { image: 'data:image/webp;base64,__STEPS_GLOW_BASE64__' },
  medical: { image: 'data:image/webp;base64,__MEDICAL_GLOW_BASE64__' },
};

/**
 * The logos the page carries: those without a site, and those whose site has a poor icon. `site`
 * stands in for a picture this installation does not have.
 * @type {Record<string, {image: string, site: string}>}
 */
const RK_KEPT_LOGOS = {
  'apple-messages': {
    image: 'data:image/jpeg;base64,__APPLE_MESSAGES_LOGO_BASE64__',
    site: 'support.apple.com',
  },
  'carte-vitale': {
    image: 'data:image/webp;base64,__CARTE_VITALE_LOGO_BASE64__',
    site: 'ameli.fr',
  },
  'garmin-pacing': {
    image: 'data:image/png;base64,__GARMIN_PACING_LOGO_BASE64__',
    site: 'garmin.com',
  },
  // The vector avoids the low-resolution favicon, including its white square background.
  'whatsapp.com': {
    image: 'data:image/svg+xml;base64,__WHATSAPP_LOGO_BASE64__',
    site: 'whatsapp.com',
  },
  peugeot: {
    image: 'data:image/svg+xml;base64,__PEUGEOT_LOGO_BASE64__',
    site: 'peugeot.fr',
  },
};

/**
 * The address of a logo: a registry's direct URL as it is, else the favicon service's large
 * icon, so that brands unknown to the service can still give their own image. Without logos, an
 * image that cannot be drawn: what stands in for a missing logo then does its work.
 *
 * @param {string} domain - a domain, or a direct https URL
 * @returns {string} the address of the logo image
 */
function rkRenderBrandIcon(domain) {
  const kept = Object.hasOwn(RK_KEPT_LOGOS, domain) ? RK_KEPT_LOGOS[domain] : null;
  if (kept && !kept.image.endsWith(',')) return kept.image;
  const site = kept ? kept.site : domain;
  if (RK_OWNER.sans_logos) return NO_IMAGE;
  return /^https:/.test(site)
    ? site
    : FAVICON_SERVICE + encodeURIComponent(site) + '&sz=' + FAVICON_SIZE_PX;
}

/**
 * A logo image that treats the favicon service's generic 16 px icon as a failure (it calls
 * `onerror`).
 *
 * @param {string} domain
 * @returns {HTMLImageElement}
 */
function rkImg(domain) {
  const image = el('img');
  image.alt = '';
  image.decoding = 'async';
  image.referrerPolicy = 'no-referrer';
  image.src = rkRenderBrandIcon(domain);
  image.addEventListener('load', () => {
    if (
      domain !== 'whatsapp.com' &&
      image.naturalWidth &&
      image.naturalWidth <= GENERIC_FAVICON_MAX_WIDTH_PX &&
      image.onerror
    )
      image.onerror();
  });
  return image;
}

/**
 * The picture of a list row (`rkListRow` options): the brand's logo, or its pictogram when there is
 * none or it fails to load.
 *
 * @param {string|null} domain
 * @param {string} icon - key of the pictogram
 * @returns {{picture: HTMLImageElement|string, logo: boolean}}
 */
function rkRowPicture(domain, icon) {
  if (!domain) return { picture: icon, logo: false };
  const image = rkImg(domain);
  image.onerror = () => {
    const box = image.closest('.rk-a-logo');
    if (box) box.classList.remove('rk-a-logo');
    image.replaceWith(createIcon(icon));
  };
  return { picture: image, logo: true };
}

/**
 * A small brand mark; when the image fails to load, the caller's fallback icon replaces it, else
 * the first letter of the name.
 *
 * @param {string} domain
 * @param {string} [name] - shown as the title and as the fallback letter (default: the domain)
 * @param {string} [className] - extra class, `mini` in a table cell
 * @param {string} [fallbackIcon] - optional icon key to show when the image fails
 * @returns {HTMLSpanElement}
 */
function rkLogo(domain, name, className, fallbackIcon) {
  const mark = el('span', 'rk-marque' + (className ? ' ' + className : ''));
  const image = rkImg(domain);
  image.onerror = () => {
    image.remove();
    mark.classList.add('sans');
    if (typeof createIcon === 'function' && fallbackIcon) {
      mark.appendChild(createIcon(fallbackIcon));
    } else {
      mark.textContent = String(name || domain)
        .trim()
        .charAt(0)
        .toUpperCase();
    }
  };
  mark.appendChild(image);
  mark.title = name || domain;
  return mark;
}

/**
 * Replaces an existing tile's icon with the named brand's logo; the icon comes back if the logo
 * fails to load.
 *
 * @param {HTMLElement} tile
 * @param {string} text - the text the brand is looked up in
 * @param {{category?: string, domain?: string}} [options] - `domain` skips the lookup; the `sport`
 *   category also knows the followed club
 * @returns {boolean} whether a logo was applied
 */
function rkApplyBrandBadge(tile, text, options = {}) {
  const { category, domain } = options;
  const resolved =
    domain ||
    rkResolveBrand(text) ||
    (category === 'sport' && rkOwnerClubIn(text) ? RK_OWNER.club.site : null);
  if (!resolved) return false;
  const previousNodes = [].slice.call(tile.childNodes);
  const image = rkImg(resolved);
  tile.textContent = '';
  tile.classList.add('rk-a-logo');
  image.onerror = () => {
    tile.classList.remove('rk-a-logo');
    tile.textContent = '';
    previousNodes.forEach((node) => {
      tile.appendChild(node);
    });
  };
  tile.appendChild(image);
  tile.title = resolved;
  return true;
}
