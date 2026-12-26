---
name: card-backdrop
description: Gives a Dashboard card or KPI tile a brand backdrop (the blurred heart of Apple Health, the Strava chevrons…), always with the same rules. Use whenever someone asks to add, change or fix the background of a card, « fond d'encart », « arrière-plan », « fond flou », « mets le fond Santé / Strava », « même fond que… », or says that a card is too dark, too light, not transparent, or cut by a straight line.
---

# Card backdrop

The card keeps the plain glass of its neighbours. Behind its text, only the coloured shape of the
logo shows, blurred and discreet. One function does it, `rkPaintGlow(card, brand)`; a new backdrop
adds an image and two lines, never CSS.

## Rules

1. **No surface of its own.** Same glass and same edge reflection as the other cards, in light and
   in dark: never a white, grey, black or tinted background, never an opaque one.
2. **Only the coloured part of the logo stays**, in the logo's own colours. Its white, grey or
   black background goes. Never another colour that « goes with » the brand (burgundy for Apple
   Health was refused).
3. **A logo without a colour** is an `ink` glow: a grey that follows the theme. Never the Garmin
   triangle: it was removed everywhere.
4. **Discreet**, about like the top card of Budget. The text keeps the theme's inks and stays
   perfectly legible: no white text forced on a card.
5. **The whole card**, title included, never the content panel alone.
6. **The blur is in the image**, never a CSS `filter`: an iPhone cuts a CSS blur with a straight
   line beside the shape. The captures made on Linux do not show that defect.
7. **One brand, one glow**: the same everywhere it is used. No CSS rule for one card.
8. **A card without a brand** may wear the glow of its subject, a plain shape in its pictogram's
   colour (`effort` flame, `steps` ring, `medical` cross). Leave some cards of a page neutral.
9. **Never on a tile of a flat strip** (`.plat`) inside a card: the strip would turn into boxes.
   A standalone tile asks for its glow with `glow: '<name>'` in its KPI item.

## Steps

1. **Is the brand already in `RK_GLOWS`** (`src/js/core/01-brands.js`)? Go to step 4.
2. **Make the image** from a square logo of at least 128 px (transparent, or on a plain
   background), kept outside the repository. System Python, no virtual environment in `PATH`:

   ```bash
   python3 .claude/skills/card-backdrop/scripts/make_glow.py /tmp/logo.png strava --tone color --strength 0.42 --zoom 1.15
   ```

   `--tone ink` for a logo without a colour. A white sign on a coloured tile (Strava, Messages)
   comes out as the sign in the colour of the tile. Look at the image it writes,
   `assets/brands/<brand>-glow.webp`: only the shape must remain.
3. **Register it** in `RK_GLOWS`. The marker is the file name in capitals; the build embeds it.

   ```js
   strava: { image: 'data:image/webp;base64,__STRAVA_GLOW_BASE64__' }, // ink: true for an ink glow
   ```
4. **Paint the card** where its frame is made (`rkWrapBlock` and its helpers, `rkKpiCell` or
   `rkKpiApplyScene` for a tile, all in `src/js/core/04-ranketta.js`):

   ```js
   rkPaintGlow(frame, 'strava');
   ```

   If the card had another backdrop, remove its old `rkPaintBackdrop` call, class and CSS.
5. **Compare** at 1440 and 390 px, light and dark, next to a card without a backdrop: same glass,
   text legible, shape recognisable but quiet. Too strong or too pale: make the image again with
   `--strength 0.7` or `1.3`. Do not touch the CSS.
   Use `--zoom 1.15` to enlarge the blurred shape by 15% around its centre without changing the
   opacity setting. The default is 1. Check both edges on a wide frame before increasing it.
   For Strava use the two orange chevrons on transparency (Simple Icons, 512 px), with the settings
   in step 2. Keep the shared glass visible around the mark.
6. **Finish** as for any change: a test that the right card gets the right glow (models in
   `tests/test_health_reading_backdrops.py`), the card's line in `design-system/DESIGN_SYSTEM.md`,
   one line in `routine-changelog.md`, `tools/verify.sh --vs origin/main`, pull request.
   `tests/test_card_backdrop_skill.py` checks the images, the registry and the CSS.

## Not models to copy

These cards have their own drawing, on purpose. Leave them unless asked:

- the skies of Santé, Traitement and Forme (`RK_CARD_SKIES`: `.rk-sky-night`, `.rk-sky-dawn`,
  `.rk-sky-horizon`, `.rk-sky-trail`) and the
  veils of the four readings (`RK_READING_VEILS`), like the garden and table of Courses: layered gradients, never a blur filter;
- Budget and Drive: glows drawn in CSS;
- the photo and logo backdrops of `rkPaintBackdrop(el, url, { logo })` (matches, music, office…):
  a CSS blur of the favicon. If one of them shows the straight line on the iPhone, move it to a glow.
