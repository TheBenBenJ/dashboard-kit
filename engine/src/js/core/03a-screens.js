const SCREENS_AHEAD = [
  'a-traiter',
  'budget',
  'sante',
  'forme',
  'pacing',
  'courses',
  'finances',
  'patrimoine',
  'freelance',
  'foot',
  'actu',
];
const SCREENS_START_DELAY_MS = 1500;
const SCREENS_STEP_GAP_MS = 60;
const SCREENS_QUIET_MS = 500;
const SCREEN_STEPS = new WeakMap();
const SCREENS_AHEAD_STATE = { timer: 0, lastInput: 0, isListening: false };
function navSlideSteps(brief, slideIndex) {
  const slide = document.querySelectorAll('#scene .diapo')[slideIndex];
  const theme = brief && brief.themes ? brief.themes[slideIndex] : null;
  if (!slide || !theme || slide.dataset.hydrated === '1') return [];
  if (!SCREEN_STEPS.has(slide))
    SCREEN_STEPS.set(
      slide,
      theme.accueil ? navHomeSteps(brief, slide) : navThemeSteps(brief, { slide, theme })
    );
  return SCREEN_STEPS.get(slide);
}
function navHomeSteps(brief, slide) {
  return [
    () => {
      slide.dataset.hydrated = '1';
      slide.appendChild(renderHomeView(brief));
      rkSmoothCharts(slide);
    },
  ];
}
function navThemeSteps(brief, { slide, theme }) {
  theme.blocs = (theme.blocs || []).filter((block) => block.type !== 'note');
  const steps = theme.blocs.map((block) => () => {
    slide.appendChild(navBuildSlideBlock(brief, block));
  });
  steps.push(() => {
    slide.dataset.hydrated = '1';
    if (theme.source_ko)
      slide.appendChild(el('div', 'note', 'Source indisponible : ' + theme.source_ko));
    rkDecorateSlide(slide, theme);
    if (slide.querySelector('[data-sym]')) navRefreshCryptoPrices();
  });
  return steps;
}
function navHydrateSlide(brief, slideIndex) {
  const steps = navSlideSteps(brief, slideIndex);
  while (steps.length) steps.shift()();
}
function screensListen() {
  if (SCREENS_AHEAD_STATE.isListening) return;
  SCREENS_AHEAD_STATE.isListening = true;
  const note = () => {
    SCREENS_AHEAD_STATE.lastInput = Date.now();
  };
  ['pointerdown', 'touchstart', 'keydown', 'wheel', 'scroll'].forEach((name) => {
    window.addEventListener(name, note, { passive: true, capture: true });
  });
}
function rkPrepareScreens(brief) {
  const state = SCREENS_AHEAD_STATE;
  clearTimeout(state.timer);
  screensListen();
  const waiting = SCREENS_AHEAD.map((id) =>
    brief.themes.findIndex((theme) => theme.id === id)
  ).filter((index) => index >= 0);
  const step = () => {
    if (briefs[dayIndex] !== brief) return;
    const isBusy = document.hidden || Date.now() - state.lastInput < SCREENS_QUIET_MS;
    if (!isBusy) {
      while (waiting.length && !navSlideSteps(brief, waiting[0]).length) waiting.shift();
      if (!waiting.length) return;
      try {
        navSlideSteps(brief, waiting[0]).shift()();
      } catch (error) {
        console.error(error);
        waiting.shift();
      }
    }
    state.timer = setTimeout(step, isBusy ? SCREENS_QUIET_MS : SCREENS_STEP_GAP_MS);
  };
  state.timer = setTimeout(step, SCREENS_START_DELAY_MS);
}
