/*
 * Builds the screens. A screen opened for the first time took 5 to 10 times longer than the next
 * times, since everything on it was drawn under the finger. The screens drawn from the page's own
 * data are now built ahead, block by block, while nobody touches the page; a tap that comes first
 * finishes what is missing.
 *
 * Declares: navHydrateSlide, rkPrepareScreens. Depends on navBuildSlideBlock (03-nav.js) and
 * rkDecorateSlide (04-ranketta.js).
 */

/**
 * The screens built ahead: all their data is in the page. The others read the server when they
 * open, and are quick to draw.
 */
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
/** After the first screen is on view and its figures have rolled, in ms. */
const SCREENS_START_DELAY_MS = 1500;
/** Between two steps: the time for the browser to paint and to answer a tap, in ms. */
const SCREENS_STEP_GAP_MS = 60;
/** The page is left alone this long after the last touch, key or scroll, in ms. */
const SCREENS_QUIET_MS = 500;

/** What is left to do for each slide being built: a list of steps, the last one decorates it. */
const SCREEN_STEPS = new WeakMap();
const SCREENS_AHEAD_STATE = { timer: 0, lastInput: 0, isListening: false };

/**
 * The steps that build a slide, in order; none when it is already built.
 *
 * @param {Brief} brief
 * @param {number} slideIndex
 * @returns {Array<function(): void>}
 */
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

/**
 * Home, in one step.
 *
 * @param {Brief} brief
 * @param {HTMLElement} slide
 * @returns {Array<function(): void>}
 */
function navHomeSteps(brief, slide) {
  return [
    () => {
      slide.dataset.hydrated = '1';
      slide.appendChild(renderHomeView(brief));
      rkSmoothCharts(slide);
    },
  ];
}

/**
 * A theme: one step per block, then the layout of the whole.
 *
 * @param {Brief} brief
 * @param {{slide: HTMLElement, theme: Theme}} target
 * @returns {Array<function(): void>}
 */
function navThemeSteps(brief, { slide, theme }) {
  // no more grey sentence at the bottom of a section; rkDecorateSlide picks
  // up blocks by position: remove them from the list, not just from rendering
  theme.blocs = (theme.blocs || []).filter((block) => block.type !== 'note');
  // `theme.resume` is never written: a screen opens on its content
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

/**
 * Builds all that is missing on a slide: what opening a screen calls.
 *
 * @param {Brief} brief
 * @param {number} slideIndex
 */
function navHydrateSlide(brief, slideIndex) {
  const steps = navSlideSteps(brief, slideIndex);
  while (steps.length) steps.shift()();
}

/** Notes every touch, key and scroll, so that the work ahead never competes with a finger. */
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

/**
 * Builds the other screens ahead, one step at a time. Starts again at each redraw of the page,
 * since a redraw empties every screen; stops by itself when the page shows newer data.
 *
 * @param {Brief} brief
 */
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
