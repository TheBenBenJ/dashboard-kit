/*
 * The sky behind the day card of the stand: the light of the hour, the sun or the moon at its
 * height, clouds that drift, rain or snow that falls. Each layer is painted once on a canvas, then
 * only moved by the stylesheet (08a-stand-sky.css): the phone stays lit for hours. No lightning:
 * nothing flashes.
 *
 * Declares: standPaintSky, standHideSky. What the sky is comes from standSkyNow (14c-stand-rules.js).
 */
const SKY_WIDTH = 1200;
const SKY_HEIGHT = 560;
const SKY_STARS = 130;
/** How the clouds of each kind are: their number, how much they hide, their tint (r, g, b). */
const SKY_CLOUDS = {
  partly: { count: 5, density: 0.5, tint: '255, 255, 255' },
  cloud: { count: 13, density: 0.34, tint: '205, 215, 228' },
  drizzle: { count: 13, density: 0.34, tint: '200, 212, 226' },
  rain: { count: 14, density: 0.4, tint: '176, 190, 208' },
  heavy: { count: 16, density: 0.42, tint: '150, 164, 184' },
  storm: { count: 16, density: 0.42, tint: '138, 144, 176' },
  snow: { count: 13, density: 0.34, tint: '212, 221, 234' },
  fog: { count: 18, density: 0.28, tint: '205, 213, 224' },
};
/** What falls: how many drops or flakes, their length in px (0: a flake), their opacity. */
const SKY_FALLS = {
  drizzle: { count: 70, length: 13, alpha: 0.3 },
  rain: { count: 170, length: 22, alpha: 0.42 },
  heavy: { count: 220, length: 30, alpha: 0.4 },
  storm: { count: 220, length: 30, alpha: 0.4 },
  snow: { count: 110, length: 0, alpha: 0.8 },
};
/** The puffs of one cloud. */
const SKY_PUFFS = 16;

/**
 * Numbers that look drawn at random but are the same each time: a sky painted again does not jump.
 * @param {number} seed
 * @returns {function(): number} between 0 and 1
 */
function skyDice(seed) {
  let state = seed;
  return () => {
    state = (state * 48271) % 2147483647;
    return state / 2147483647;
  };
}

/**
 * A layer painted once.
 * @param {string} className
 * @param {number} height in px
 * @param {function(CanvasRenderingContext2D, function(): number): void} paint
 * @returns {HTMLCanvasElement}
 */
function skyLayer(className, height, paint) {
  const canvas = el('canvas', className);
  canvas.width = SKY_WIDTH;
  canvas.height = height;
  const pen = canvas.getContext('2d');
  if (pen) paint(pen, skyDice(className.length * 7919 + height));
  return canvas;
}

/** A soft round spot, full in its middle. */
function skySpot(pen, { x, y, radius, color, alpha }) {
  const light = pen.createRadialGradient(x, y, 0, x, y, radius);
  light.addColorStop(0, 'rgba(' + color + ', ' + alpha + ')');
  light.addColorStop(0.55, 'rgba(' + color + ', ' + alpha * 0.55 + ')');
  light.addColorStop(1, 'rgba(' + color + ', 0)');
  pen.fillStyle = light;
  pen.fillRect(x - radius, y - radius, radius * 2, radius * 2);
}

/** One cloud: soft spots along a flat base, higher in the middle. */
function skyCloud(pen, dice, { x, y, width, density, tint }) {
  for (let index = 0; index < SKY_PUFFS; index++) {
    const along = (index + dice()) / SKY_PUFFS;
    const rise = Math.sin(along * Math.PI);
    const radius = width * (0.09 + 0.13 * rise * (0.6 + 0.4 * dice()));
    skySpot(pen, {
      x: x + (along - 0.5) * width,
      y: y - rise * radius * (0.3 + 0.7 * dice()),
      radius,
      color: tint,
      alpha: density,
    });
  }
}

/** @returns {HTMLCanvasElement} the clouds of a kind; `isNear`: larger, lower and fewer */
function skyClouds({ count, density, tint }, isNear) {
  return skyLayer('sk-clouds ' + (isNear ? 'near' : 'far'), SKY_HEIGHT, (pen, dice) => {
    const total = Math.ceil(isNear ? count / 2 : count);
    for (let index = 0; index < total; index++)
      skyCloud(pen, dice, {
        x: ((index + 0.2 + 0.6 * dice()) / total) * SKY_WIDTH,
        y: SKY_HEIGHT * (isNear ? 0.3 + 0.5 * dice() : 0.08 + 0.42 * dice()),
        width: (isNear ? 420 : 280) * (0.7 + 0.6 * dice()),
        density: isNear ? density * 0.6 : density,
        tint,
      });
  });
}

/** @returns {HTMLCanvasElement} the stars, a few of them brighter */
function skyStars() {
  return skyLayer('sk-stars', SKY_HEIGHT, (pen, dice) => {
    for (let index = 0; index < SKY_STARS; index++) {
      pen.fillStyle = 'rgba(255, 255, 255, ' + (0.35 + 0.65 * dice() ** 2) + ')';
      pen.beginPath();
      pen.arc(dice() * SKY_WIDTH, dice() * SKY_HEIGHT, 0.6 + 1.1 * dice() ** 3, 0, Math.PI * 2);
      pen.fill();
    }
  });
}

/**
 * What falls, on two heights of sky that are the same: moved by one of them, it starts again
 * without a seam.
 * @returns {HTMLCanvasElement}
 */
function skyFall({ count, length, alpha }) {
  const className = 'sk-fall ' + (length ? 'rain' : 'snow');
  return skyLayer(className, SKY_HEIGHT * 2, (pen, dice) => {
    pen.lineCap = 'round';
    for (let index = 0; index < count; index++) {
      const x = dice() * SKY_WIDTH;
      const y = dice() * SKY_HEIGHT;
      const size = 0.5 + 0.5 * dice();
      pen.strokeStyle = 'rgba(255, 255, 255, ' + alpha * size + ')';
      pen.lineWidth = length ? 1.4 * size : 5 * size;
      [y - SKY_HEIGHT, y, y + SKY_HEIGHT].forEach((top) => {
        pen.beginPath();
        pen.moveTo(x, top);
        pen.lineTo(x, top + length * size + 0.01);
        pen.stroke();
      });
    }
  });
}

/** @returns {Array<HTMLElement>} the layers of a sky, from the farthest to the nearest */
function skyLayers({ kind, light }) {
  const layers = [];
  const isOpen = kind === 'clear' || kind === 'partly';
  if (light === 'night' && isOpen) layers.push(skyStars());
  if (isOpen) layers.push(el('i', 'sk-star'));
  const clouds = SKY_CLOUDS[kind];
  if (clouds) layers.push(skyClouds(clouds, false), skyClouds(clouds, true));
  if (SKY_FALLS[kind]) layers.push(skyFall(SKY_FALLS[kind]));
  return layers;
}

/**
 * Shows the sky of the moment behind the whole stand; the layers are only painted again when it
 * changes.
 * @param {StandView} view
 * @param {StandSky} sky
 */
function standPaintSky({ overlay, sky: scene }, sky) {
  overlay.dataset.sky = sky.kind;
  overlay.dataset.light = sky.light;
  scene.style.setProperty('--sky-height', sky.height);
  const drawn = sky.kind + ' ' + sky.light;
  if (scene.dataset.drawn === drawn) return;
  scene.dataset.drawn = drawn;
  scene.replaceChildren(...skyLayers(sky));
}

/** Gives the usual background back: the other cards are read on it, and nothing moves unseen. */
function standHideSky({ overlay, sky: scene }) {
  delete overlay.dataset.sky;
  delete overlay.dataset.light;
  delete scene.dataset.drawn;
  scene.replaceChildren();
}
