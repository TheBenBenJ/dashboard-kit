/* The header, the menus and the readings: what the page says about the person, and the way to its services. */

/** Who the data comes from, as the service asks, with the way to its site. */
const kitCreditRow =
  (menu) =>
  ({ name, link }) =>
    rkBuildMenuRow(menu, {
      icon: createIcon('prise'),
      label: `Données de ${name}`,
      onSelect: () => window.open(link, '_blank', 'noopener'),
    });

/** The menu of a card: what feeds it, and a new reading of its services. */
function rkBuildKebab(capability, title) {
  const wrapper = el('div', 'rk-kebab-w');
  const kebab = el('button', 'rk-kebab');
  kebab.type = 'button';
  kebab.setAttribute('aria-label', `Options de ${title}`);
  kebab.innerHTML = rkSvg(RK_GLYPHS.dots);
  const menu = el('div', 'rk-menu');
  const sources = rkBuildMenuRow(menu, {
    icon: rkMenuGlyph(RK_GLYPHS.sliders),
    label: 'Choisir les sources',
    onSelect: () => KIT.openSources(capability),
  });
  const rhythm = rkBuildMenuRow(menu, {
    icon: createIcon('rk-horloge'),
    label: 'Régler la fréquence',
    onSelect: () => KIT.openRhythm(capability),
  });
  const relaunch = rkBuildMenuRow(menu, {
    icon: createIcon('refresh'),
    label: 'Synchroniser maintenant',
    onSelect: () => {
      relaunch.disabled = true;
      rkRequestRefresh();
      setTimeout(() => {
        relaunch.disabled = false;
      }, RK_REFRESH_COOLDOWN_MS);
    },
  });
  rkBuildMenuGroup(menu, KIT.isWritten(capability) ? [sources] : [sources, rhythm, relaunch]);
  rkBuildMenuGroup(menu, KIT.creditsOf(capability).map(kitCreditRow(menu)));
  rkAttachMenu(wrapper, kebab, menu);
  return wrapper;
}

/** Gives each card fed by a service the menu that says which one. */
function rkRenderContextPanel(scope) {
  const slides = scope ? [scope] : document.querySelectorAll('#scene .diapo[data-rub]');
  for (const slide of slides) {
    const usual = KIT_CAPABILITIES[slide.dataset.rub];
    if (!usual) continue;
    slide.querySelectorAll('.rk-cadre > .rk-cadre-t').forEach((header) => {
      const capability = KIT_CARD_CAPABILITIES[header.parentElement.dataset.type] || usual;
      if (header.querySelector('.rk-kebab-w') || header.closest('[data-no-menu]')) return;
      header.appendChild(rkBuildKebab(capability, header.textContent.trim()));
    });
  }
}

function kitAddMenu(place, capability, title) {
  if (place && !place.querySelector('.rk-kebab-w'))
    place.appendChild(rkBuildKebab(capability, title));
}

const KIT_PLUG_LABELS = { calendar: 'Brancher un agenda', weather: 'Brancher la météo' };

/** Under the day, the way to plug in what the home page waits for. */
function kitOfferToPlug(day, missing) {
  if (!missing.length || day.querySelector('.kit-actions')) return;
  const nothing = day.querySelector('.ja-suite > .vide');
  if (nothing && missing.includes('calendar'))
    nothing.textContent = 'Aucun agenda branché pour l’instant.';
  const row = el('div', 'kit-actions');
  const button = (capability) =>
    rkButton(KIT_PLUG_LABELS[capability], { onClick: () => KIT.openSources(capability) });
  row.append(...missing.map(button));
  day.append(row);
}

/** The same menu on the weather and on the day, whose list is drawn again for each day looked at. */
function kitHomeMenus({ a_brancher: missing }) {
  const day = document.querySelector('.journal .sem-jour');
  const addToDay = () => {
    kitAddMenu(day.querySelector(':scope > h3'), 'calendar', 'l’agenda');
    kitOfferToPlug(day, missing);
  };
  kitAddMenu(document.querySelector('.journal .hm-txt > small'), 'weather', 'la météo');
  if (!day) return;
  addToDay();
  new MutationObserver(addToDay).observe(day, { childList: true });
}

/** The last answers of the routines, above the summary of each screen, whatever screen is open. */
function kitHomeReadings(brief) {
  const { lectures } = brief;
  if (!lectures.length) return;
  const home = brief.themes.findIndex((theme) => theme.accueil);
  navHydrateSlide(brief, home);
  const summary = document.querySelectorAll('#scene .diapo')[home].querySelector('.hs');
  const row = el('div', 'hs-row photos');
  const cards = lectures.map((lecture) => {
    const block = { ...lecture, _section: 'livre' };
    const frame = rkCardFrame(renderAnalysisBlock(block), { block, title: block.sur_titre });
    rkPaintHalo(frame, 'lecture');
    return frame;
  });
  row.append(...cards);
  summary.prepend(row);
}

/** The first letter of the name: the kit has no portrait to show. */
function rkProfilePicture() {
  const letter = KIT.profile.name.trim().charAt(0).toUpperCase();
  const picture = el('span', 'rk-avatar kit-initial', letter);
  if (!letter) picture.appendChild(createIcon('tk-moi'));
  return picture;
}

function rkBuildProfileMenu(_brief, sidebarToggle) {
  const menu = el('div', 'rk-menu');
  const theme = rkBuildThemeRow(menu);
  const sidebar = rkBuildSidebarRow(menu, sidebarToggle);
  rkBuildMenuGroup(menu, [theme.row, sidebar.row]);
  rkBuildMenuGroup(menu, [
    rkBuildMenuRow(menu, {
      icon: createIcon('refresh'),
      label: 'Actualiser les relevés',
      onSelect: rkRequestRefresh,
    }),
    rkBuildMenuRow(menu, {
      icon: createIcon('prise'),
      label: 'Services branchés',
      onSelect: () => rkNavigateToTabId('services'),
    }),
  ]);
  rkBuildMenuGroup(menu, [
    rkBuildMenuRow(menu, {
      icon: createIcon('tk-retour'),
      label: 'Se déconnecter',
      onSelect: () => KIT.signOut(),
    }),
  ]);
  const onOpen = () => {
    theme.sync();
    sidebar.sync();
  };
  return { menu, onOpen };
}

const RK_READING_TABS = [{ id: 'lectures', icon: RK_READING_ICON, label: 'Toutes les lectures' }];

function rkRenderReadingView(brief) {
  document.getElementById('rk-lecture')?.remove();
  const page = el('section', 'diapo rk-lecture-page');
  page.id = 'rk-lecture';
  page.appendChild(readingsPage(brief));
  document.getElementById('scene').appendChild(page);
}

/** In the bar of the phone, a group of one screen has the name and the pictogram of that screen. */
const KIT_GROUP_LOOKS = RK_TAB_BAR_ITEMS.map((item) => ({ ...item }));

function kitNameGroups({ themes }) {
  RK_TAB_BAR_ITEMS.forEach((item, index) => {
    const [only, ...others] = themes.filter(({ id }) => RK_NAV_GROUPS[index].ids.includes(id));
    const isAlone = only && !others.length;
    Object.assign(item, isAlone ? { label: only.titre, icon: only.id } : KIT_GROUP_LOOKS[index]);
  });
}

const KIT_DAY = 'Revenir au Dashboard';
const KIT_DAY_ORDER = 5; // between the view switch and the first group of the menu

/** The way back to the day, which another program shows: in the menu, and in the header of a phone. */
function kitAddWayBack() {
  const back = el('button', 'onglet kit-retour');
  back.type = 'button';
  back.style.order = KIT_DAY_ORDER;
  back.append(createIcon('tk-retour'), el('span', 'lib', KIT_DAY));
  back.onclick = () => location.assign('/');
  document.getElementById('onglets').append(back);
  const button = rkButton('Retour', { onClick: () => location.assign('/') });
  button.classList.add('kit-retour-tel');
  document.querySelector('#rk-barre .rk-filtres').prepend(button);
}

/** Dresses the page once its cards are there: menus, header, bar of the phone. */
function rkPostRender(brief) {
  document.body.classList.add('rk');
  document.body.classList.toggle('rk-replie', readStorage('rk:replie') === '1');
  document.body.classList.toggle('kit-reglages', Boolean(brief.seuls_reglages));
  rkBuildSidebar(brief);
  rkBuildHeader(brief);
  rkDecoratePage(brief);
  if (brief.seuls_reglages) kitAddWayBack();
  else kitHomeMenus(brief);
  kitHomeReadings(brief);
  document.getElementById('rk-lecture')?.remove();
  kitNameGroups(brief);
  rkBuildTabBar(brief);
  rkSyncThemeColor();
  rkBindCompactHeader();
  rkBindStage();
  if (RK_VIEW_STATE === 'lecture') rkSetViewMode('lecture');
  else rkUpdateActiveTab(themeIndex);
}

/** `#budget/comptes` opens a part of a screen. */
function rkApplyHashRoute(route) {
  if (!route?.detail) return;
  document.querySelector(`#scene .diapo[data-rub="${route.id}"]`)?.rkPartie?.(route.detail);
}

/** The kit has no conversation about a screen. */
function chatUpdateEntry() {}

/** The menus already offer a new reading: the agenda has no button of its own. */
function createRefreshButton() {}
