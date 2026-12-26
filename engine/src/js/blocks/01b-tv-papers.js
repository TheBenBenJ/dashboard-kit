const NAME_KEY_LENGTH = 3;
const HIGHLIGHT_MS = 1800;
const EVENING_START = '18:00';
const TV_SPORT_ORDER = [
  'Football',
  'Formule 1',
  'Moto GP',
  'MMA',
  'Boxe',
  'Rugby',
  'Tennis',
  'Basket-ball',
  'Football américain',
  'Hockey sur glace',
  'Baseball',
];
const TV_FOLD_KEY = 'rk:tv-sports';
const TV_OPEN_SPORT = 'Football';
const TINT_HASH_MULTIPLIER = 31;
const HUE_DEGREES = 360;
const TINT_SATURATION_LIGHTNESS = ' 55% 46%';
const BADGE_MAX_WORDS = 3;
const MATCH_STOP_WORD =
  /^(fc|as|sc|cf|ac|sv|rc|us|ca|club|stade|olympique|athletic|de|du|des|la|le|les|et|the|of)$/;
const BADGE_STOP_WORD = /^(fc|as|sc|cf|ac|sv|rc|us|club|de|du|des|la|le|les|et)$/i;
function tvMatchKey(name) {
  const normalizedName = (name || '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/paris[\s-]*(sg|saint[\s-]*germain)|\bpsg\b/, 'psg')
    .replace(/[^a-z0-9 ]/g, ' ');
  const words = normalizedName.split(/\s+/).filter((word) => word && !MATCH_STOP_WORD.test(word));
  return words.map((word) => word.slice(0, NAME_KEY_LENGTH)).join(' ');
}
function tvIsSameMatch(teamsA, teamsB) {
  if (!teamsA || !teamsB) return false;
  const keysA = { home: tvMatchKey(teamsA.home), away: tvMatchKey(teamsA.away) };
  const keysB = { home: tvMatchKey(teamsB.home), away: tvMatchKey(teamsB.away) };
  const sameWord = (first, second) => {
    const [firstWord] = first.split(' ');
    const [secondWord] = second.split(' ');
    return first === second || (firstWord === secondWord && firstWord.length >= NAME_KEY_LENGTH);
  };
  return (
    (sameWord(keysA.home, keysB.home) && sameWord(keysA.away, keysB.away)) ||
    (sameWord(keysA.home, keysB.away) && sameWord(keysA.away, keysB.home))
  );
}
function isBetsBlock(block) {
  return block.type === 'liens' && block.titre === 'Paris du soir';
}
function indexBets(brief) {
  if (brief._betIndex) return brief._betIndex;
  const out = [];
  (brief.themes || []).forEach((theme) => {
    (theme.blocs || []).forEach((block) => {
      if (isBetsBlock(block))
        block.items.forEach((item, i) => {
          const title = (item.titre || '').split(/\s*:\s*/)[0];
          const teams = tvExtractTeams(title);
          item._id = 'pari-' + i;
          if (teams) out.push({ teamPair: teams, item: item, id: item._id });
        });
    });
  });
  brief._betIndex = out;
  return out;
}
function isFullTvGuide(block) {
  return block.type === 'tv' && !block.sport;
}
function indexTvMatches(brief) {
  if (brief._tvMatchIndex) return brief._tvMatchIndex;
  const out = [];
  (brief.themes || []).forEach((theme) => {
    (theme.blocs || []).forEach((block) => {
      if (isFullTvGuide(block))
        (block.jours || []).forEach((day, dayPos) => {
          day.items.forEach((item, i) => {
            const teams = tvExtractTeams(item.titre);
            item._id = 'tv-' + dayPos + '-' + i;
            if (teams) out.push({ teamPair: teams, item: item, programmeDay: day, id: item._id });
          });
        });
    });
  });
  brief._tvMatchIndex = out;
  return out;
}
function navigateToItem(id, isSource) {
  const { themes } = window.BRIEF_COURANT;
  const position = themes.findIndex((theme) => (theme.blocs || []).some(isSource));
  if (position < 0) return;
  rkScrollToSection(position, themes[position].blocs.find(isSource).partie);
  const target = document.getElementById(id);
  if (!target) return;
  ['.tv-jour.replie', '.tv-bloc.replie'].forEach((selector) => {
    const folded = target.closest(selector);
    if (folded) tvSetFolded(folded, false);
  });
  target.scrollIntoView({ block: 'center', behavior: 'smooth' });
  target.classList.add('cible');
  setTimeout(() => {
    target.classList.remove('cible');
  }, HIGHLIGHT_MS);
}
function tvExtractTeams(matchTitle) {
  const parts = matchTitle.match(/^(.{2,40}?)\s+[\/\-–]\s+(.{2,40})$/);
  if (!parts || /multiplex/i.test(matchTitle)) return null;
  return { home: parts[1].trim(), away: parts[2].trim() };
}
function tvChannelBadge(name) {
  if (/paris-?sg|psg/i.test(name)) return 'PSG';
  let words = name
    .replace(/[()]/g, '')
    .split(/\s+/)
    .filter((word) => !BADGE_STOP_WORD.test(word));
  if (!words.length) words = name.split(/\s+/);
  if (words.length >= 2)
    return words
      .slice(0, BADGE_MAX_WORDS)
      .map((word) => word.charAt(0))
      .join('')
      .toUpperCase();
  return words[0].slice(0, BADGE_MAX_WORDS).toUpperCase();
}
function tvChannelTint(name) {
  let hash = 0;
  for (let k = 0; k < name.length; k++)
    hash = (hash * TINT_HASH_MULTIPLIER + name.charCodeAt(k)) >>> 0;
  return 'hsl(' + (hash % HUE_DEGREES) + TINT_SATURATION_LIGHTNESS + ')';
}
function tvRenderChannel(name) {
  const label = name.replace('CANAL+ Ligue 1 Uber Eats', 'Canal+ Ligue 1');
  const badge = el('em', 'chaine', label);
  badge.title = label;
  return badge;
}
function tvSportIcon(sport) {
  const iconName =
    {
      Football: 'ballon',
      Rugby: 'rugby',
      'Formule 1': 'volant',
      'Moto GP': 'volant',
      Cyclisme: 'velo',
      Tennis: 'tennis',
      'Basket-ball': 'basket',
      Basket: 'basket',
      'Football américain': 'rugby',
      'Hockey sur glace': 'palet',
      Baseball: 'tennis',
      MMA: 'rk-eclair',
      Boxe: 'rk-eclair',
      Judo: 'rk-eclair',
    }[sport] || 'foot';
  return createIcon(iconName);
}
function tvNow() {
  const now = new Date();
  return {
    nowHm: ('0' + now.getHours()).slice(-2) + ':' + ('0' + now.getMinutes()).slice(-2),
    today: [
      now.getFullYear(),
      ('0' + (now.getMonth() + 1)).slice(-2),
      ('0' + now.getDate()).slice(-2),
    ].join('-'),
  };
}
function tvItemDate(day, item) {
  return item.date || day.date;
}
function tvAiring(day, item, clock) {
  const date = tvItemDate(day, item);
  const now = clock.today + 'T' + clock.nowHm;
  const start = date + 'T' + item.heure;
  let end = '';
  if (item.fin) {
    const endDay = new Date(date + 'T00:00Z');
    if (item.fin <= item.heure) endDay.setUTCDate(endDay.getUTCDate() + 1);
    end = endDay.toISOString().slice(0, date.length) + 'T' + item.fin;
  }
  return {
    live: start <= now && end > now,
    past: end !== '' && end <= now,
    coming: start > now,
  };
}
function tvSportGroups(items) {
  const groups = new Map();
  items.forEach((item) => {
    const sport = item.sport === 'Basket' ? 'Basket-ball' : item.sport || 'Autres';
    if (!groups.has(sport)) groups.set(sport, []);
    groups.get(sport).push(item);
  });
  const rank = (sport) => {
    const position = TV_SPORT_ORDER.indexOf(sport);
    return position < 0 ? TV_SPORT_ORDER.length : position;
  };
  return [...groups]
    .map(([sport, programmes]) => ({ sport, items: programmes }))
    .sort((a, b) => rank(a.sport) - rank(b.sport) || a.sport.localeCompare(b.sport, 'fr'));
}
function tvSetFolded(box, folded) {
  box.classList.toggle('replie', folded);
  box.firstElementChild.setAttribute('aria-expanded', String(!folded));
}
function tvMakeFoldHeader(header, onToggle) {
  header.classList.add('bascule');
  header.setAttribute('role', 'button');
  header.tabIndex = 0;
  header.onclick = onToggle;
  header.onkeydown = (event) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      onToggle();
    }
  };
}
function tvFoldChoices() {
  try {
    return JSON.parse(readStorage(TV_FOLD_KEY)) || {};
  } catch (parseError) {
    return {};
  }
}
function tvIsSportFolded(sport) {
  return tvFoldChoices()[sport] ?? sport !== TV_OPEN_SPORT;
}
function tvFoldSport(card, sport, folded) {
  writeLocalStorage(TV_FOLD_KEY, JSON.stringify({ ...tvFoldChoices(), [sport]: folded }));
  [...card.querySelectorAll('.tv-bloc')]
    .filter((box) => box.dataset.sport === sport)
    .forEach((box) => {
      tvSetFolded(box, folded);
    });
}
function tvBuildList(items, { day, clock }) {
  const list = el('ul');
  items.forEach((item) => {
    list.appendChild(tvBuildRow({ day, item, clock }));
  });
  return list;
}
function tvBuildSport(group, { card, day, clock }) {
  const box = el('div', 'tv-bloc');
  box.dataset.sport = group.sport;
  const header = tvBuildSportHeader(group);
  tvMakeFoldHeader(header, () => {
    tvFoldSport(card, group.sport, !box.classList.contains('replie'));
  });
  box.appendChild(header);
  box.appendChild(tvBuildList(group.items, { day, clock }));
  tvSetFolded(box, tvIsSportFolded(group.sport));
  return box;
}
function tvBuildSportHeader(group) {
  const header = el('h6', 'tv-groupe');
  header.appendChild(tvSportIcon(group.sport));
  header.appendChild(el('span', null, group.sport));
  header.appendChild(el('em', null, String(group.items.length)));
  return header;
}
function tvBuildDayHeader(context) {
  const { day, dayPos, section, clock } = context;
  const { today } = clock;
  const header = el('h5');
  if (dayPos > 0 && day.date > today) {
    header.setAttribute('aria-expanded', 'false');
    tvMakeFoldHeader(header, () => {
      tvSetFolded(section, !section.classList.contains('replie'));
    });
  }
  const evening =
    day.date === today && day.items.some((entry) => entry.date || entry.heure >= EVENING_START);
  header.appendChild(
    el('span', null, day.date === today ? (evening ? 'Ce soir' : "Aujourd'hui") : day.libelle)
  );
  const airing = day.items.filter((entry) => tvAiring(day, entry, clock).live).length;
  const upcoming =
    day.date <= today ? day.items.find((entry) => tvAiring(day, entry, clock).coming) : null;
  header.appendChild(
    el(
      'em',
      null,
      airing
        ? airing + ' en direct maintenant'
        : upcoming
          ? 'prochain à ' + rkShortDate(upcoming.heure, 'heure')
          : day.items.length + ' direct' + (day.items.length > 1 ? 's' : '')
    )
  );
  return header;
}
function tvBuildVisual(item, teams) {
  const visual = el('div', 'tv-vis');
  if (teams) {
    const badgeA = el('span', 'blason');
    badgeA.textContent = tvChannelBadge(teams.home);
    badgeA.style.background = tvChannelTint(teams.home);
    const badgeB = el('span', 'blason');
    badgeB.textContent = tvChannelBadge(teams.away);
    badgeB.style.background = tvChannelTint(teams.away);
    if (typeof rkRenderCrest === 'function') {
      const logos = item.logos || [];
      const isFootball = /^football$/i.test(item.sport || '');
      if (logos[0] || isFootball) rkRenderCrest(badgeA, teams.home, logos[0]);
      if (logos[1] || isFootball) rkRenderCrest(badgeB, teams.away, logos[1]);
    }
    visual.appendChild(badgeA);
    visual.appendChild(badgeB);
  } else {
    const sportEl = el('span', 'blason sport');
    sportEl.appendChild(tvSportIcon(item.sport));
    visual.appendChild(sportEl);
  }
  return visual;
}
function tvSetWishLabel(button, text) {
  button.title = text;
  button.setAttribute('aria-label', text);
}
function tvWishRequestBody(already, programme) {
  const { day, item, key } = programme;
  return already
    ? { action: 'retirer', cle: key }
    : {
        action: 'ajouter',
        cle: key,
        titre: item.titre,
        sport: item.sport,
        sous_titre: item.sous_titre,
        chaine: item.chaine,
        date: tvItemDate(day, item),
        heure: item.heure,
        fin: item.fin,
      };
}
function tvToggleWish(button, row, programme) {
  const already = row.classList.contains('souhait');
  button.disabled = true;
  fetch('/tv-wish', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(tvWishRequestBody(already, programme)),
  })
    .then((response) => response.json())
    .then((reply) => {
      button.disabled = false;
      if (reply.ok) {
        tvMarkWish(row.dataset.cle, !already);
      } else tvSetWishLabel(button, reply.erreur || 'Échec');
    })
    .catch(() => {
      button.disabled = false;
      tvSetWishLabel(button, 'Hors ligne');
    });
}
function tvMarkWish(key, wished) {
  document.querySelectorAll('.tv-li[data-cle]').forEach((row) => {
    if (row.dataset.cle !== key) return;
    row.classList.toggle('souhait', wished);
    const button = row.querySelector('.tv-souhait');
    if (!button) return;
    button.setAttribute('aria-pressed', String(wished));
    tvSetWishLabel(button, wished ? 'Retirer de mon agenda' : 'Ajouter à mon agenda');
  });
}
function tvBuildAgendaButton(row, programme) {
  const button = rkRowAction('Ajouter à mon agenda', {
    icon: 'rk-etoile',
    onClick: (_button, event) => {
      event.stopPropagation();
      event.preventDefault();
      tvToggleWish(button, row, programme);
    },
  });
  button.classList.add('tv-souhait');
  return button;
}
function tvBuildRow(programme) {
  const { day, item, clock } = programme;
  const { live, past } = tvAiring(day, item, clock);
  const teams = tvExtractTeams(item.titre);
  const timeEl = el('time', 'tv-h' + (live ? ' direct' : ''));
  timeEl.appendChild(el('b', null, rkShortDate(item.heure, 'heure')));
  const row = rkListRow({
    picture: tvBuildVisual(item, teams),
    title: teams ? teams.home + ' vs ' + teams.away : item.titre,
    subtitle: item.sous_titre || null,
    trailing: [item.chaine ? tvRenderChannel(item.chaine) : null],
    className:
      'tv-li' +
      (item.vedette ? ' vedette' : '') +
      (live ? ' en-direct' : '') +
      (past ? ' passe' : ''),
  });
  if (teams) row.querySelector('.rk-li-tx b').replaceWith(sportEventTitle(teams));
  row.appendChild(timeEl);
  if (item._id) row.id = item._id;
  const bets = window.BRIEF_COURANT ? indexBets(window.BRIEF_COURANT) : [];
  const bet = teams ? bets.filter((entry) => tvIsSameMatch(entry.teamPair, teams))[0] : null;
  if (bet) {
    const betName = bet.item.titre.split(/\s*:\s*/)[1] || bet.item.titre;
    const betLink = rkRowAction('Pari : ' + betName, {
      icon: 'foot',
      onClick: () => navigateToItem(bet.id, isBetsBlock),
    });
    betLink.addEventListener('click', (event) => event.stopPropagation());
    row.querySelector('.rk-li-dr').prepend(betLink);
  }
  if (SYNC_ENABLED && !past) {
    const key = tvItemDate(day, item) + '|' + item.heure + '|' + item.titre;
    row.dataset.cle = key;
    row.querySelector('.rk-li-dr').appendChild(tvBuildAgendaButton(row, { day, item, key }));
  }
  return row;
}
function tvLoadWishes(card) {
  fetch('/tv-wishes', { cache: 'no-store' })
    .then((response) => response.json())
    .then((reply) => {
      const keys = {};
      (reply.items || []).forEach((wish) => {
        keys[wish.cle] = 1;
      });
      card.querySelectorAll('.tv-li[data-cle]').forEach((row) => {
        if (keys[row.dataset.cle]) tvMarkWish(row.dataset.cle, true);
      });
    })
    .catch(() => {});
}
function renderTvBlock(block) {
  const card = el('div', 'carte tv');
  const head = el('div', 'tv-tete');
  const titleBox = el('div');
  titleBox.appendChild(el('h4', null, block.titre));
  head.appendChild(titleBox);
  card.appendChild(head);
  const clock = tvNow();
  if (window.BRIEF_COURANT) indexTvMatches(window.BRIEF_COURANT);
  (block.jours || []).forEach((originalDay, dayPos) => {
    const day = {
      ...originalDay,
      items: originalDay.items.filter((item) => !tvAiring(originalDay, item, clock).past),
    };
    if (!day.items.length) return;
    const section = el('div', 'tv-jour' + (dayPos > 0 && day.date > clock.today ? ' replie' : ''));
    section.appendChild(tvBuildDayHeader({ day, dayPos, section, clock }));
    if (block.sport) section.appendChild(tvBuildList(day.items, { day, clock }));
    else
      tvSportGroups(day.items).forEach((group) => {
        section.appendChild(tvBuildSport(group, { card, day, clock }));
      });
    card.appendChild(section);
  });
  if (SYNC_ENABLED) tvLoadWishes(card);
  return card;
}
function renderKpisBlock(block) {
  const kpiGrid = el('div', 'kpis');
  block.items.forEach((kpi) => {
    const card = el('div', 'carte kpi');
    card.appendChild(el('small', null, kpi.libelle));
    card.appendChild(el('b', null, kpi.valeur));
    if (kpi.note) card.appendChild(el('span', null, kpi.note));
    kpiGrid.appendChild(card);
  });
  return packFullRows(kpiGrid);
}
