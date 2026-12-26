const RK_LOG_PAGE = 30;
const RK_LOG_TICK_MS = 1000;
const RK_LOG_IDLE_TICKS = 2;
const RK_LOG_DEMAND_MS = 8000;
const RK_LOG_FAILURE_MS = 4000;
const RK_LOG_TIMELINE_WIDTH = 1440;
const RK_LOG_TIMELINE_HEIGHT = 34;
const RK_LOG_BAR_WIDTH = 5;
const RK_LOG_MIN_BAR = 5;
const RK_LOG_MS_PER_SECOND = 1000;
const RK_LOG_MINUTES_PER_HOUR = 60;
const RK_LOG_GAUGE_FULL_PERCENT = 100;
const RK_LOG_STATE = {
  'collectors/web.py': { name: 'Cours et actu', icon: 'actu' },
  'collectors/garmin.py': { name: 'Garmin', icon: 'rk-coeur', brand: 'garmin' },
  'collectors/health.py': { name: 'Santé', icon: 'sante' },
  'collectors/batteries.py': { name: 'Batteries', icon: 'rk-batterie' },
  'collectors/gmail.py': { name: 'Gmail', icon: 'mail' },
  'collectors/strava.py': { name: 'Strava', icon: 'activite', brand: 'strava' },
  'collectors/maps.py': { name: 'Cartes', icon: 'navigation' },
  'collectors/missions.py': { name: 'Missions', icon: 'missions', brand: 'free-work' },
  'collectors/groceries.py': { name: 'Courses', icon: 'courses' },
  'collectors/agenda.py': { name: 'Agenda', icon: 'agenda' },
  'collectors/calendar_workouts.py': { name: 'Séances de l’agenda', icon: 'forme' },
  'collectors/weekly_workouts.py': { name: 'Séances de la semaine', icon: 'forme' },
  'collectors/football.py': { name: 'Foot', icon: 'foot' },
  'collectors/knowledge.py': { name: 'Apprendre', icon: 'rk-etoile' },
  'collectors/exercises.py': { name: 'Exercices', icon: 'image' },
  'collectors/keep.py': { name: 'Notes', icon: 'fichier' },
  'collectors/lineups.py': { name: 'Compos', icon: 'ballon' },
  'collectors/betting.py': { name: 'Paris', icon: 'euro' },
  'collectors/freelance.py': { name: 'Freelance', icon: 'freelance' },
  'write_brief.py': { name: 'Rédaction', icon: 'sparkles' },
  'build_site.py': { name: 'Page', icon: 'accueil' },
  'collectors/daily_recap.py': { name: 'Récap du jour', icon: 'rk-tel' },
  'collecte-web.py': { name: 'Cours et actu', icon: 'actu' },
  'collecte-garmin.py': { name: 'Garmin', icon: 'rk-coeur', brand: 'garmin' },
  'collecte-sante.py': { name: 'Santé', icon: 'sante' },
  'collecte-batteries.py': { name: 'Batteries', icon: 'rk-batterie' },
  'collecte-gmail.py': { name: 'Gmail', icon: 'mail' },
  'collecte-strava.py': { name: 'Strava', icon: 'activite', brand: 'strava' },
  'collecte-cartes.py': { name: 'Cartes', icon: 'navigation' },
  'collecte-missions.py': { name: 'Missions', icon: 'missions', brand: 'free-work' },
  'collecte-courses.py': { name: 'Courses', icon: 'courses' },
  'collecte-agenda.py': { name: 'Agenda', icon: 'agenda' },
  'collecte-seances-agenda.py': { name: 'Séances de l’agenda', icon: 'forme' },
  'collecte-foot.py': { name: 'Foot', icon: 'foot' },
  'collecte-savoir.py': { name: 'Apprendre', icon: 'rk-etoile' },
  'collecte-exercices.py': { name: 'Exercices', icon: 'image' },
  'collecte-keep.py': { name: 'Notes', icon: 'fichier' },
  'collecte-compos.py': { name: 'Compos', icon: 'ballon' },
  'collecte-paris.py': { name: 'Paris', icon: 'euro' },
  'collecte-freelance.py': { name: 'Freelance', icon: 'freelance' },
  'rediger.py': { name: 'Rédaction', icon: 'sparkles' },
  'construire.py': { name: 'Page', icon: 'accueil' },
  'recap-du-jour.py': { name: 'Récap du jour', icon: 'rk-tel' },
};
function rkLogName(script) {
  const entry = RK_LOG_STATE[script];
  return entry
    ? entry.name
    : String(script)
        .replace(/^(?:collectors\/|collecte-)|\.py$/g, '')
        .replace(/^./, (letter) => letter.toUpperCase());
}
function rkLogSummary(step) {
  const text = String(step.resume || '');
  const match = text.match(/^([^:]{2,24}?)\s*:\s*/);
  return match && match[1].toLowerCase() === rkLogName(step.s).toLowerCase()
    ? text.slice(match[0].length)
    : text;
}
function rkLogOrigin(passage) {
  return passage.origine === 'auto'
    ? 'Automatique'
    : passage.origine === 'demande'
      ? 'À la demande'
      : passage.origine || '';
}
function rkLogTodo(step) {
  return step.etat === 'attente';
}
function rkLogIsRunning(step) {
  return step.etat !== 'sautee' && step.etat !== 'attente';
}
function rkLogUpdateMenu(status) {
  fetch('/refresh-runs?n=3', { cache: 'no-store' })
    .then((response) => response.json())
    .then((journal) => {
      status.textContent = (journal.passages || []).some((pass) => pass.etat === 'en_cours')
        ? 'en cours'
        : '';
    })
    .catch(() => {});
}
function rkLogTimelineBar(event, maxCount) {
  const hour = new Date(event.t * RK_LOG_MS_PER_SECOND);
  const height = Math.max(
    RK_LOG_MIN_BAR,
    Math.round(RK_LOG_TIMELINE_HEIGHT * Math.sqrt((event.d || 0) / maxCount))
  );
  const toneClass =
    event.e === 'echec'
      ? ' class="echec"'
      : event.e === 'ok' || event.e === 'en_cours'
        ? ''
        : ' class="autre"';
  return (
    '<rect x="' +
    (hour.getHours() * RK_LOG_MINUTES_PER_HOUR + hour.getMinutes()) +
    '" y="' +
    (RK_LOG_TIMELINE_HEIGHT - height) +
    '" width="' +
    RK_LOG_BAR_WIDTH +
    '" height="' +
    height +
    '"' +
    toneClass +
    '><title>' +
    rkShortDate(event.t, 'heure') +
    (event.d != null ? ' · ' + rkDuration(event.d, { precise: true }) : '') +
    '</title></rect>'
  );
}
function rkLogTimeline(frame, data) {
  const events = data.jour || [];
  const maxCount = Math.max.apply(null, events.map((dayEvent) => dayEvent.d || 0).concat(1));
  const real = events.filter((dayEvent) => dayEvent.e !== 'refus');
  const failures = events.filter((dayEvent) => dayEvent.e === 'echec').length;
  const bars = events.map((event) => rkLogTimelineBar(event, maxCount)).join('');
  frame.innerHTML =
    '<svg viewBox="0 0 ' +
    RK_LOG_TIMELINE_WIDTH +
    ' ' +
    RK_LOG_TIMELINE_HEIGHT +
    '" preserveAspectRatio="none" aria-hidden="true">' +
    bars +
    '</svg><div class="rk-jr-axe"><span>0 h</span><span>6 h</span><span>12 h</span><span>18 ' +
    'h</span><span>24 h</span></div><div class="rk-jr-recap">' +
    real.length +
    ' passage' +
    (real.length > 1 ? 's' : '') +
    ' aujourd’hui, ' +
    (failures ? failures + ' avec un échec' : 'aucun échec') +
    '</div>';
}
function rkLogCreateView(panel) {
  const head = el('div', 'rk-jr-tete');
  const statusEl = el('span');
  const textEl = el('span', 'rk-jr-tx');
  const view = {
    panel: panel,
    shown: RK_LOG_PAGE,
    version: '',
    data: null,
    clockSkew: 0,
    reading: false,
    requestedAt: 0,
    failedAt: 0,
    ticks: 0,
    openRows: {},
    cache: {},
    head: head,
    statusEl: statusEl,
    textEl: textEl,
    button: rkButton('Actualiser', {
      primary: true,
      onClick: () => {
        rkLogRequestRefresh(view);
      },
    }),
    gauge: el('div', 'vt-jauge'),
    gaugeFill: el('i'),
    timeline: el('div', 'rk-jr-frise'),
    body: el('div', 'rk-jr-corps'),
  };
  const gaugeBar = el('div', 'p');
  statusEl.setAttribute('aria-live', 'polite');
  gaugeBar.appendChild(view.gaugeFill);
  view.gauge.appendChild(gaugeBar);
  [statusEl, textEl, view.button, view.gauge].forEach((child) => {
    head.appendChild(child);
  });
  [head, view.timeline, view.body].forEach((child) => {
    panel.appendChild(child);
  });
  view.gauge.hidden = true;
  view.settle = rkHoldLoading(view.body, { key: 'fiche-actualisations', guess: [{ rows: 8 }] });
  return view;
}
function rkLogRequestRefresh(view) {
  view.requestedAt = Date.now();
  rkLogUpdateButton(view);
  fetch('/refresh', { method: 'POST' })
    .then((response) => {
      if (!response.ok) throw new Error(response.status);
      rkLogLoad(view);
    })
    .catch(() => {
      view.requestedAt = 0;
      view.failedAt = Date.now();
      rkLogUpdateButton(view);
    });
}
function rkLogUpdateButton(view) {
  const running = view.data && view.data.passages.some((pass) => pass.etat === 'en_cours');
  const now = Date.now();
  const label = running
    ? 'En cours'
    : now - view.requestedAt < RK_LOG_DEMAND_MS
      ? 'Demandé'
      : now - view.failedAt < RK_LOG_FAILURE_MS
        ? 'Échec'
        : 'Actualiser';
  if (view.button.textContent !== label) view.button.textContent = label;
  view.button.disabled = label === 'En cours' || label === 'Demandé';
}
function rkLogCachedNode({ view, key, signature, build }) {
  let entry = view.cache[key];
  if (!entry || entry.sig !== signature) {
    entry = { sig: signature, n: build() };
    view.cache[key] = entry;
  }
  return entry.n;
}
function rkLogElapsed(view, start) {
  return rkDuration(Math.floor(Date.now() / RK_LOG_MS_PER_SECOND + view.clockSkew - start), {
    precise: true,
  });
}
function rkLogStepRow(view, step) {
  const entry = RK_LOG_STATE[step.s] || {};
  let badge = null;
  let subtitle = '';
  if (step.etat === 'en_cours') {
    badge = rkStatusBadge(rkLogElapsed(view, step.debut), 'bleu');
    badge.dataset.debut = step.debut;
    subtitle = 'En cours';
  } else if (step.etat === 'attente') subtitle = 'À venir';
  else if (step.etat === 'interrompue') {
    badge = rkStatusBadge('Arrêtée', 'ambre');
  } else if (step.etat === 'echec') {
    badge = rkStatusBadge('Échec', 'rouge');
    subtitle = step.erreur || rkLogSummary(step);
  } else {
    badge = rkStatusBadge(rkDuration(step.duree, { precise: true }), 'vert');
    subtitle = rkLogSummary(step);
  }
  const li = rkListRow({
    picture: entry.icon || 'refresh',
    title: rkLogName(step.s),
    subtitle,
    trailing: badge,
  });
  li.classList.add('rk-jr-' + step.etat);
  li.dataset.jrS = step.s;
  if (entry.brand) rkApplyBrandBadge(li.querySelector('.rk-li-pic'), entry.brand);
  return li;
}
function rkLogStepRows(view, passage) {
  const steps = passage.etapes
    .filter((step) => step.etat !== 'sautee')
    .map((step) =>
      rkLogCachedNode({
        view,
        key: passage.id + ':' + step.s,
        signature: JSON.stringify(step),
        build: () => rkLogStepRow(view, step),
      })
    );
  const skipped = passage.etapes.filter((step) => step.etat === 'sautee');
  if (!skipped.length) return steps;
  const skippedText = skipped
    .map(
      (step) => rkLogName(step.s) + (step.depuis ? ' à ' + rkShortDate(step.depuis, 'heure') : '')
    )
    .join(', ');
  steps.push(
    rkLogCachedNode({
      view,
      key: passage.id + ':sautees',
      signature: skippedText,
      build: function () {
        const li = rkListRow({
          picture: 'rk-horloge',
          title: 'Encore frais, pas relus',
          subtitle: skippedText,
        });
        li.dataset.jrS = 'sautees';
        return li;
      },
    })
  );
  return steps;
}
function rkLogPassageBadge(passage, failedSteps) {
  if (passage.etat === 'en_cours') return rkStatusBadge('En cours', 'bleu');
  if (passage.etat === 'interrompu') return rkStatusBadge('Interrompu', 'ambre');
  if (failedSteps.length)
    return rkStatusBadge(
      failedSteps.length + ' échec' + (failedSteps.length > 1 ? 's' : ''),
      'rouge'
    );
  return rkStatusBadge(passage.etapes.filter(rkLogIsRunning).length + ' ok', 'vert');
}
function rkLogPassageRow(view, passage) {
  const failedSteps = passage.etapes.filter((step) => step.etat === 'echec');
  const timeEl = el('span', null, rkShortDate(passage.debut, 'heure'));
  let li;
  if (passage.etat === 'refus')
    li = rkListRow({
      picture: timeEl,
      title: rkLogOrigin(passage),
      subtitle: passage.raison,
      trailing: rkStatusBadge('Sans effet'),
    });
  else
    li = rkListRow({
      picture: timeEl,
      title: rkLogOrigin(passage),
      subtitle: failedSteps
        .map((step) => rkLogName(step.s))
        .concat(passage.duree != null ? [rkDuration(passage.duree, { precise: true })] : [])
        .join(' · '),
      trailing: rkLogPassageBadge(passage, failedSteps),
      onOpen: () => {
        view.openRows[passage.id] = !view.openRows[passage.id];
        rkLogPaint(view);
      },
    });
  li.classList.add('rk-jr-p');
  return li;
}
function rkLogSectionTitle({ view, key, heading, subtitle }) {
  return rkLogCachedNode({
    view,
    key: 't:' + key,
    signature: heading + '|' + subtitle,
    build: () => {
      const titleBox = el('div', 'rk-jr-t');
      titleBox.appendChild(el('h3', null, heading));
      if (subtitle) titleBox.appendChild(el('small', null, subtitle));
      return titleBox;
    },
  });
}
function rkLogShowStatus(view, label, tone) {
  const key = label + '|' + (tone || '');
  if (view.statusEl.dataset.sig === key) return;
  view.statusEl.dataset.sig = key;
  view.statusEl.textContent = '';
  if (label) view.statusEl.appendChild(rkStatusBadge(label, tone));
}
function rkLogRenderRunningHead(view, running) {
  const active = running.etapes.filter((step) => step.etat === 'en_cours')[0];
  const left = running.etapes.filter(rkLogTodo).length;
  const stepTotal = running.etapes.length;
  rkLogShowStatus(view, 'En cours', 'bleu');
  view.textEl.appendChild(
    document.createTextNode(active ? rkLogName(active.s) + ' · ' : 'Démarrage')
  );
  if (active) {
    const clock = el('span', null, rkLogElapsed(view, active.debut));
    clock.dataset.debut = active.debut;
    view.textEl.appendChild(clock);
  }
  view.gaugeFill.style.width =
    Math.round(
      (RK_LOG_GAUGE_FULL_PERCENT * (stepTotal - left - (active ? 1 : 0))) / Math.max(1, stepTotal)
    ) + '%';
}
function rkLogRenderHeader(view, running, last) {
  view.textEl.textContent = '';
  view.gauge.hidden = !running;
  if (running) {
    rkLogRenderRunningHead(view, running);
    return;
  }
  if (!last) {
    rkLogShowStatus(view, '');
    view.textEl.textContent = 'Aucun passage noté pour l’instant';
    return;
  }
  const failedSteps = last.etapes.filter((step) => step.etat === 'echec').length;
  if (last.etat === 'interrompu') rkLogShowStatus(view, 'Interrompu', 'ambre');
  else if (failedSteps)
    rkLogShowStatus(view, failedSteps + ' échec' + (failedSteps > 1 ? 's' : ''), 'rouge');
  else rkLogShowStatus(view, 'À jour', 'vert');
  const data = view.data;
  view.textEl.textContent =
    data.prochain && data.prochain > data.maintenant
      ? 'Prochain passage vers ' + rkShortDate(data.prochain, 'heure')
      : '';
}
function rkLogMeasure(view) {
  view.body.querySelectorAll('.rk-li[data-jr-s]:not([data-vu])').forEach((li) => {
    const small = li.querySelector('.rk-li-tx small');
    li.dataset.vu = '1';
    if (small && small.scrollHeight > small.clientHeight + 1)
      rkMakeFocusableAction(li, () => {
        li.classList.toggle('plein');
      });
  });
}
function rkLogLastSection(view, last, running) {
  const listEl = rkLogCachedNode({
    view,
    key: 'ul:der',
    signature: '',
    build: () => el('ul', 'rk-liste'),
  });
  rkReconcileChildren(listEl, rkLogStepRows(view, last));
  return [
    rkLogSectionTitle({
      view,
      key: 'der',
      heading: running ? 'En cours' : 'Dernier passage',
      subtitle:
        rkShortDate(last.debut, 'heure') +
        ' · ' +
        rkLogOrigin(last) +
        (last.duree != null ? ' · ' + rkDuration(last.duree, { precise: true }) : ''),
    }),
    listEl,
  ];
}
function rkLogGroupByDay(passages, last) {
  const days = [];
  const byDay = {};
  passages.forEach((passage) => {
    if (passage === last) return;
    const label = rkDayTitle(passage.debut);
    if (!byDay[label]) {
      byDay[label] = { label: label, passages: [] };
      days.push(byDay[label]);
    }
    byDay[label].passages.push(passage);
  });
  return days;
}
function rkLogDayRows(view, passages) {
  const rows = [];
  passages.forEach((passage) => {
    const li = rkLogCachedNode({
      view,
      key: 'p:' + passage.id,
      signature: JSON.stringify(passage),
      build: () => rkLogPassageRow(view, passage),
    });
    rows.push(li);
    if (passage.etat === 'refus') return;
    li.setAttribute('aria-expanded', view.openRows[passage.id] ? 'true' : 'false');
    if (!view.openRows[passage.id]) return;
    const detail = rkLogCachedNode({
      view,
      key: 'd:' + passage.id,
      signature: '',
      build: () => {
        const detailItem = el('li', 'rk-jr-det');
        detailItem.appendChild(el('ul', 'rk-liste'));
        return detailItem;
      },
    });
    rkReconcileChildren(detail.firstChild, rkLogStepRows(view, passage));
    rows.push(detail);
  });
  return rows;
}
function rkLogMoreNode(view) {
  return rkLogCachedNode({
    view,
    key: 'plus',
    signature: '',
    build: () => {
      const more = el('div', 'rk-jr-plus');
      more.appendChild(
        rkButton('Plus ancien', {
          onClick: () => {
            view.shown += RK_LOG_PAGE;
            view.version = '';
            rkLogLoad(view);
          },
        })
      );
      return more;
    },
  });
}
function rkLogPaint(view) {
  const passages = view.data.passages;
  const real = passages.filter((pass) => pass.etat !== 'refus');
  const running = real.filter((pass) => pass.etat === 'en_cours')[0];
  const last = running || real[0];
  const blocks = [];
  rkLogRenderHeader(view, running, last);
  rkLogTimeline(view.timeline, view.data);
  if (last) blocks.push(...rkLogLastSection(view, last, running));
  rkLogGroupByDay(passages, last).forEach((day) => {
    const listEl = rkLogCachedNode({
      view,
      key: 'ul:' + day.label,
      signature: '',
      build: () => el('ul', 'rk-liste'),
    });
    rkReconcileChildren(listEl, rkLogDayRows(view, day.passages));
    blocks.push(
      rkLogSectionTitle({ view, key: 'j:' + day.label, heading: day.label, subtitle: '' }),
      listEl
    );
  });
  if (view.data.total > passages.length) blocks.push(rkLogMoreNode(view));
  rkReconcileChildren(view.body, blocks);
  rkLogMeasure(view);
  rkLogUpdateButton(view);
}
function rkLogLoad(view) {
  if (view.reading || document.hidden) return;
  view.reading = true;
  fetch('/refresh-runs?n=' + view.shown + '&v=' + encodeURIComponent(view.version), {
    cache: 'no-store',
  })
    .then((response) => response.json())
    .then((journal) => {
      if (!journal.version) throw new Error('journal absent');
      view.version = journal.version;
      view.settle(true);
      if (journal.passages) {
        view.data = journal;
        view.clockSkew = journal.maintenant - Date.now() / RK_LOG_MS_PER_SECOND;
        rkLogPaint(view);
      }
    })
    .catch(() => {
      view.settle(false);
      if (!view.data) view.textEl.textContent = 'Journal indisponible pour l’instant';
    })
    .then(() => {
      view.reading = false;
    });
}
function rkLogTick(view, timer) {
  if (!document.contains(view.panel)) {
    clearInterval(timer);
    return;
  }
  view.panel.querySelectorAll('[data-debut]').forEach((clock) => {
    clock.textContent = rkLogElapsed(view, parseFloat(clock.dataset.debut));
  });
  rkLogUpdateButton(view);
  if (
    ++view.ticks % RK_LOG_IDLE_TICKS === 0 ||
    (view.data && view.data.passages.some((pass) => pass.etat === 'en_cours'))
  )
    rkLogLoad(view);
}
function rkOpenRefreshLogModal() {
  rkOpenSheetModal({
    title: 'Actualisations',
    subtitle: 'En direct',
    fill: (panel) => {
      const view = rkLogCreateView(panel);
      rkLogLoad(view);
      const timer = setInterval(() => {
        rkLogTick(view, timer);
      }, RK_LOG_TICK_MS);
    },
  });
}
