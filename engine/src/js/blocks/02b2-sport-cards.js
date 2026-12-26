const SPORT_RESULTS_HALO = 'courses';
const SPORT_RESULT_DAYS = 3;
const SPORT_SEASON_BREAK_DAYS = 45;
const SPORT_LAST_MATCH_LABEL = /^dernier match/i;
const SPORT_PODIUM_RANKS = ['1er', '2e', '3e'];
function sportClubResult(blocks) {
  const figure = blocks
    .filter((block) => block.type === 'kpis')
    .flatMap((block) => block.items || [])
    .find((item) => SPORT_LAST_MATCH_LABEL.test(item.libelle || ''));
  if (!figure || !figure.date) return null;
  const [teams, ...competition] = String(figure.note || '').split(', ');
  const [home, away] = teams.split(' - ');
  if (!home || !away) return null;
  const [homeLogo, awayLogo] = figure.logos || [];
  return {
    tone: 'foot',
    when: figure.date,
    sides: [
      { name: home, logo: homeLogo },
      { name: away, logo: awayLogo },
    ],
    home,
    away,
    subtitle: competition.join(', '),
    right: String(figure.valeur).replace(/\s*-\s*/, ' – '),
  };
}
function sportMatchResult(match, { tone, subtitle }) {
  const [homeLogo, awayLogo] = match.logos || [];
  return {
    tone,
    when: match.quand,
    sides: [
      { name: match.domicile, logo: homeLogo },
      { name: match.exterieur, logo: awayLogo },
    ],
    home: match.domicile,
    away: match.exterieur,
    subtitle,
    right: match.score[0] + ' – ' + match.score[1],
  };
}
function sportBlockResults(block) {
  if (block.type === 'ligue1')
    return (block.matchs || [])
      .filter((match) => match.suivi && match.etat === 'fini' && match.score)
      .map((match) => sportMatchResult(match, { tone: 'foot', subtitle: block.titre }));
  if (block.type === 'bleus')
    return (block.derniers || [])
      .filter((match) => match.score)
      .map((match) => sportMatchResult(match, { tone: 'bleus', subtitle: 'Les Bleus' }));
  if (block.type === 'mma')
    return (block.resultats || []).map((result) => ({
      tone: 'mma',
      when: result.quand,
      sides: result.combattants.map((fighter) => ({ name: fighter.nom, logo: fighter.drapeau })),
      title: result.combattants
        .map((fighter) => fighter.court || fighter.nom)
        .join(result.gagnant ? ' bat ' : SPORT_VERSUS),
      subtitle: 'MMA',
      right: sportShortMethod(result.methode) || 'Nul',
    }));
  const race = block.type === 'f1' && block.dernier;
  if (!race || !(race.podium || []).length) return [];
  const [winner] = race.podium;
  return [
    {
      tone: 'f1',
      when: race.quand,
      sides: [{ name: race.nom, logo: race.drapeau }],
      title: race.nom,
      subtitle: 'Formule 1',
      right: winner.court || winner.nom,
    },
  ];
}
function sportRecentResult(blocks, today) {
  const results = [sportClubResult(blocks), ...blocks.flatMap(sportBlockResults)]
    .filter((result) => result && sportDaysUntil(result.when, today) >= -SPORT_RESULT_DAYS)
    .sort((first, second) => second.when.localeCompare(first.when));
  return results.find((result) => result.tone === 'foot') || results[0] || null;
}
function sportRows(events) {
  const list = el('ul', 'rk-liste');
  events.forEach((event) => list.appendChild(sportEventRow(event)));
  return list;
}
function sportStandingsCard(standings) {
  const list = el('ol', 'so-ranks');
  const [leader] = standings.pilotes;
  standings.pilotes.forEach((driver) => {
    const row = el('li');
    const isLeader = driver === leader;
    const points = sportFormatPoints(isLeader ? driver.points : leader.points - driver.points);
    row.append(
      el('i', null, driver.rang ? String(driver.rang) : ''),
      sportEventCrest({ name: driver.nom, logo: driver.drapeau }),
      el('b', null, driver.court || driver.nom),
      el('span', null, isLeader ? points + ' pts' : 'à ' + points + ' pts')
    );
    row.title = [
      driver.nom,
      driver.ecurie,
      sportFormatPoints(driver.points) + ' points',
      driver.victoires && driver.victoires + (driver.victoires > 1 ? ' victoires' : ' victoire'),
    ]
      .filter(Boolean)
      .join(', ');
    list.appendChild(row);
  });
  const rounds = 'après ' + standings.manche + (standings.manche > 1 ? ' manches' : ' manche');
  return rkCard({ halo: 'f1', title: 'Classement', side: rounds, content: list });
}
function sportRacePlace(name) {
  return name.replace(/^Grand Prix (du |de la |des |de l['’]|d['’]|de )?/, '');
}
function sportSeasonIsOver({ prochain: race, classement: standings, manches: rounds }, today) {
  const isFar = !race || sportDaysUntil(race.quand, today) > SPORT_SEASON_BREAK_DAYS;
  const isRun = !!rounds && !!standings && standings.manche >= rounds;
  return isFar && isRun && (standings.pilotes || []).length > 0;
}
function sportRaceTile(block, today) {
  const { prochain: race, dernier: last, classement: standings } = block;
  if (sportSeasonIsOver(block, today))
    return sportChampionTile(standings, String((last && last.quand) || today).slice(0, 4));
  if (!race) return null;
  return sportCountTile(sportNextEvents([block])[0], {
    today,
    facts: (race.seances || []).map((session) => ({
      label: session.nom.replace('Essais libres', 'Essais'),
      value: sportShortWhen(session.quand, today),
    })),
  });
}
function sportRaceCards(block, today) {
  const { prochain: race, dernier: last, classement: standings } = block;
  const podium = ((last && last.podium) || []).map((driver, index) => ({
    sides: [{ name: driver.nom, logo: driver.drapeau }],
    title: driver.court || driver.nom,
    subtitle: driver.ecurie,
    right: SPORT_PODIUM_RANKS[index],
  }));
  const isOver = sportSeasonIsOver(block, today);
  const following = [isOver ? race : null, ...(block.ensuite || [])]
    .filter(Boolean)
    .map((next) => ({
      sides: [{ name: next.nom, logo: next.drapeau }],
      title: sportRacePlace(next.nom),
      subtitle: [next.lieu, sportShortDay(next.quand, today)].filter(Boolean).join(' · '),
      right: rkShortDate(next.quand, 'heure'),
    }));
  return pacingRow(
    [
      standings && (standings.pilotes || []).length ? sportStandingsCard(standings) : null,
      podium.length
        ? rkCard({
            halo: 'prevoir',
            title: 'Dernier Grand Prix',
            side: sportRacePlace(last.nom),
            content: sportRows(podium),
          })
        : null,
      following.length
        ? rkCard({ halo: 'recents', title: 'Ensuite', content: sportRows(following) })
        : null,
    ],
    'so-trio'
  );
}
function sportFightTile(block, today) {
  const [night] = block.soirees || [];
  if (!night) return null;
  const bout = sportMainBout(night);
  const weight = bout ? sportFightSubtitle({ ...bout, principal: false }) : '';
  return sportCountTile(sportNextEvents([block])[0], {
    today,
    facts: [
      { label: 'Soirée', value: sportNightName(night) },
      {
        label: 'Lieu',
        value: String(night.lieu || '')
          .split(', ')
          .pop(),
      },
      { label: 'Chaîne', value: night.chaine },
      { label: 'Catégorie', value: weight },
    ].filter((fact) => fact.value),
  });
}
function sportLaterNights(nights, today) {
  return sportRows(
    nights.map((night) => {
      const count = night.combats.length + (night.autres || 0);
      return {
        sides: [{ name: night.lieu || night.org, logo: night.drapeau }],
        title: night.nom,
        subtitle: [
          sportShortDay(night.quand, today),
          count > 1 ? count + ' combats' : sportFightSubtitle(night.combats[0]),
        ]
          .filter(Boolean)
          .join(' · '),
        chips: [night.chaine ? tvRenderChannel(night.chaine) : null],
        right: rkShortDate(night.quand, 'heure'),
        onOpen: () => openFightNightModal(night),
      };
    })
  );
}
function sportFightCards(block, today) {
  const [night, ...later] = block.soirees || [];
  const results = block.resultats || [];
  const bout = night && sportMainBout(night);
  const others = night ? night.combats.filter((fight) => fight !== bout) : [];
  const resultList = el('ul', 'rk-liste');
  results.forEach((result) => resultList.appendChild(sportFightResult(result)));
  const card = (halo, title, content) => rkCard({ halo, title, content });
  return pacingRow(
    [
      others.length || (night && night.autres)
        ? card(
            'mma',
            'Les autres combats',
            sportRenderFightsList({ combats: others, autres: night.autres })
          )
        : null,
      later.length ? card('recents', 'Ensuite', sportLaterNights(later, today)) : null,
      results.length ? card(SPORT_RESULTS_HALO, 'Derniers résultats', resultList) : null,
    ],
    'so-trio'
  );
}
