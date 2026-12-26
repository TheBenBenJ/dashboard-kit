
/* ================= Design System Catalogue Renderer ================= */
function dsEl(tag, cls, txt) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (txt != null) n.textContent = txt;
  return n;
}

function dsSpec(opts) {
  const sec = dsEl('section', 'ds-spec' + (opts.allowBreak ? ' ds-allow-break' : ''));
  const head = dsEl('div', 'ds-spec-head');
  const titleBox = dsEl('div', 'ds-spec-title');
  titleBox.appendChild(dsEl('h3', null, opts.title));
  if (opts.code) titleBox.appendChild(dsEl('span', 'ds-code-pill', opts.code));
  if (opts.exception) titleBox.appendChild(dsEl('span', 'ds-exc-pill', 'Exception charte'));
  head.appendChild(titleBox);
  if (opts.replaces) head.appendChild(dsEl('span', 'ds-dep-pill', 'Remplace : ' + opts.replaces));
  sec.appendChild(head);
  if (opts.desc) sec.appendChild(dsEl('p', 'ds-spec-desc', opts.desc));

  const body = dsEl('div', 'ds-spec-body');
  if (opts.render) opts.render(body);
  sec.appendChild(body);

  if (opts.challenges && opts.challenges.length) {
    const ch = dsEl('div', 'ds-challenge');
    ch.appendChild(dsEl('div', 'ds-challenge-h', 'Points à challenger'));
    const ul = dsEl('ul');
    opts.challenges.forEach((c) => {
      const li = dsEl('li');
      li.innerHTML = c;
      ul.appendChild(li);
    });
    ch.appendChild(ul);
    sec.appendChild(ch);
  }
  return sec;
}

function dsDualStage(renderFn, opts) {
  opts = opts || {};
  const wrap = dsEl('div', 'ds-stages' + (opts.stack ? ' stack' : ''));
  [
    { label: 'Thème clair', dark: false },
    { label: 'Thème sombre', dark: true },
  ].forEach((mode) => {
    const st = dsEl(
      'div',
      'ds-stage rk-vu' + (mode.dark ? ' ds-dark' : '') + (opts.cadreBg ? ' cadre-bg' : '')
    );
    st.appendChild(dsEl('div', 'ds-stage-lbl', mode.label));
    const slot = dsEl('div', 'ds-stage-slot');
    renderFn(slot, mode.dark);
    st.appendChild(slot);
    wrap.appendChild(st);
  });
  return wrap;
}

/** Sample rows of the Drive sheet, shared by the still mock-up and the live sheet. */
function SAMPLE_SHEET_ROWS() {
  return [
    { label: 'Montant', value: '68,40 €' },
    { label: 'Statut', value: rkStatusBadge('Confirmée', 'vert') },
    { label: 'Retrait', value: 'mer. 25 nov., 18 h 30' },
    { label: 'Articles', value: '24 produits' },
    { label: 'Magasin', value: 'Carrefour Rennes Alma' },
    { label: 'Budget', value: 'Alimentation (dans le budget)' },
  ];
}

function dsChapterHeader(num, title, pageBreak) {
  const h = dsEl('div', 'ds-chapter' + (pageBreak ? ' page-break' : ''));
  h.appendChild(dsEl('h2', null, title));
  h.appendChild(dsEl('span', 'ds-chapter-num', 'Cahier ' + num));
  return h;
}

/* ---------------- 01. FONDATIONS & TOKENS ---------------- */
function mountFondations(root) {
  // 1. 9 Rules
  root.appendChild(
    dsSpec({
      title: 'Les 9 règles de la charte',
      code: 'DESIGN_SYSTEM.md',
      desc: 'Principes directeurs non négociables qui encadrent chaque rubrique, vignette et fiche du Dashboard perso.',
      render: (body) => {
        const rules = [
          ['1', 'Bleu + gris', 'Bleu #2F55D4 en accent, gris neutres ailleurs. Pictos pleins (B1) sur carré neutre ; couleurs secondaires réservées aux graphiques et sujets.'],
          ['2', 'Aucun encart coloré', 'Ni fond teinté ni bordure colorée à aucun état. Seule exception au fond : un rendez-vous en aplat bleu à texte blanc.'],
          ['3', 'Aucune pastille d’état', 'Plus de point vert/ambre/rouge devant un titre, dans un badge ou une case. L’état passe par le texte, le picto ou le switch.'],
          ['4', 'Le relief dit « ça se clique »', 'Ce qui est cliquable porte un léger relief (--rk-relief) ; le reste est plat, états compris. Pas de halo ni de lueur.'],
          ['5', 'Pas de carte dans une carte', 'Une carte entière (.rk-cadre) se soulève de la page ; dedans, uniquement des listes à filets et des bandeaux .plat.'],
          ['6', 'Peu de texte', 'L’essentiel à l’écran, le détail en fiche (rkFiche). Pas de phrase d’intro ni de note de bas de carte.'],
          ['7', 'Du visuel et du réel', 'Vraies données, logos de marque, graphes plutôt que listes stylées. Jamais deux fois le même picto dans un même bandeau.'],
          ['8', 'Quatre vues', 'Vérifier à 1440 px, 390 px, en sombre et en 9:16 (1015 px menu ouvert) via @container. Aucune couleur en dur.'],
          ['9', 'Pas de texte bleu (A1)', 'Le texte reste noir, blanc ou gris. Le bleu passe dans une forme : souligné 3 px d’onglet, picto plein, bouton plein.'],
        ];
        const grid = dsEl('div', 'ds-rules-grid');
        rules.forEach((r) => {
          const card = dsEl('div', 'ds-rule-card');
          card.appendChild(dsEl('div', 'ds-rule-n', r[0]));
          card.appendChild(dsEl('h4', null, r[1]));
          card.appendChild(dsEl('p', null, r[2]));
          grid.appendChild(card);
        });
        body.appendChild(grid);
      },
      challenges: [
        '<b>Tension règle 3 vs règle 2</b> : sans fond teinté, sans pastille NI couleur d’état, le texte gras et l’icône suffisent-ils à attirer l’œil en urgence sur un écran dense ?',
      ],
    })
  );

  // 2. Neutral & Semantic Colors
  root.appendChild(
    dsSpec({
      title: 'Tokens neutres, accent & états (Clair / Sombre)',
      code: '--rk-* · --bk-*',
      desc: 'Toutes les couleurs de surface, de texte, de filet et d’état dans leurs valeurs exactes clair (gauche) et sombre (droite).',
      render: (body) => {
        const swatches = [
          ['Accent bleu', '--rk-bleu', '#2F55D4', '#3B63E6'],
          ['Fond page', '--rk-fond', '#FFFFFF', '#0A0A0A'],
          ['Cadre bloc', '--rk-cadre', '#F5F5F5', '#141414'],
          ['Panneau', '--rk-panneau', '#FFFFFF', '#1B1B1B'],
          ['Texte principal', '--rk-texte', '#171717', '#FAFAFA'],
          ['Texte secondaire', '--rk-t2', '#525252', '#D4D4D4'],
          ['Texte discret', '--rk-t3', '#737373', '#A3A3A3'],
          ['Texte atténué', '--rk-t4', '#A3A3A3', '#737373'],
          ['Filet principal', '--rk-bord', '#E5E5E5', '#2A2A2A'],
          ['Filet fin', '--rk-bord-2', '#EDEDED', '#222222'],
          ['État bon', '--rk-vert', '#16A34A', '#4ADE80'],
          ['État alerte', '--rk-ambre', '#B45309', '#FBBF24'],
          ['État erreur', '--rk-rouge', '#DC2626', '#F87171'],
          ['Hors budget', '--rk-hors-budget', '#404040', '#DCDCDC'],
          ['Budget OK (adouci)', '--bk-ok', '#2D9754', '#60CF89'],
          ['Budget trop (adouci)', '--bk-trop', '#BF3C3C', '#E07F7F'],
        ];
        const grid = dsEl('div', 'ds-swatch-grid');
        swatches.forEach((s) => {
          const card = dsEl('div', 'ds-swatch');
          const pair = dsEl('div', 'ds-swatch-pair');
          const h1 = dsEl('div', 'ds-swatch-half', s[2]);
          h1.style.background = s[2];
          h1.style.color = isLightHex(s[2]) ? '#171717' : '#ffffff';
          const h2 = dsEl('div', 'ds-swatch-half', s[3]);
          h2.style.background = s[3];
          h2.style.color = isLightHex(s[3]) ? '#171717' : '#ffffff';
          pair.appendChild(h1);
          pair.appendChild(h2);
          card.appendChild(pair);
          const m = dsEl('div', 'ds-swatch-meta');
          m.appendChild(dsEl('b', null, s[0]));
          m.appendChild(dsEl('code', null, s[1]));
          card.appendChild(m);
          grid.appendChild(card);
        });
        body.appendChild(grid);
      },
      challenges: [
        '<b>Contraste de --rk-t4</b> (#A3A3A3 sur #FFFFFF ≈ 2,5:1) : acceptable uniquement pour des repères décoratifs, jamais pour une information utile.',
        '<b>Double système de couleurs d’état</b> : <code>--rk-rouge / --rk-vert</code> vs les versions adoucies <code>--bk-trop / --bk-ok</code> du Budget — faut-il généraliser la version adoucie partout ?',
      ],
    })
  );

  // 3. Generic 14-color palette & Data colors
  root.appendChild(
    dsSpec({
      title: 'Palette générique (14 teintes) & Couleurs des données',
      code: '--rk-c-* · --d-*',
      desc: 'Palette générique et table canonique « un type de donnée = une couleur » utilisée en Santé, Pacing, Forme et leurs vignettes.',
      render: (body) => {
        const gen = [
          ['Rouge', '--rk-c-rouge', '#E11D48', '#FB7185'],
          ['Orange', '--rk-c-orange', '#EA580C', '#FB923C'],
          ['Ambre', '--rk-c-ambre', '#D97706', '#FBBF24'],
          ['Jaune', '--rk-c-jaune', '#CA8A04', '#FACC15'],
          ['Vert', '--rk-c-vert', '#16A34A', '#4ADE80'],
          ['Sarcelle', '--rk-c-sarcelle', '#0D9488', '#2DD4BF'],
          ['Cyan', '--rk-c-cyan', '#0891B2', '#22D3EE'],
          ['Ciel', '--rk-c-ciel', '#0284C7', '#38BDF8'],
          ['Bleu', '--rk-c-bleu', '#2F55D4', '#6D8DF5'],
          ['Indigo', '--rk-c-indigo', '#6366F1', '#A5B4FC'],
          ['Violet', '--rk-c-violet', '#7C3AED', '#A78BFA'],
          ['Pourpre', '--rk-c-pourpre', '#9333EA', '#C084FC'],
          ['Rose', '--rk-c-rose', '#DB2777', '#F472B6'],
          ['Ardoise', '--rk-c-ardoise', '#475569', '#94A3B8'],
        ];
        const g1 = dsEl('div', 'ds-swatch-grid cols-7');
        gen.forEach((s) => {
          const card = dsEl('div', 'ds-swatch');
          const pair = dsEl('div', 'ds-swatch-pair');
          const h1 = dsEl('div', 'ds-swatch-half', '');
          h1.style.background = s[2];
          const h2 = dsEl('div', 'ds-swatch-half', '');
          h2.style.background = s[3];
          pair.appendChild(h1);
          pair.appendChild(h2);
          card.appendChild(pair);
          const m = dsEl('div', 'ds-swatch-meta');
          m.appendChild(dsEl('b', null, s[0]));
          m.appendChild(dsEl('code', null, s[1].replace('--rk-c-', '')));
          card.appendChild(m);
          g1.appendChild(card);
        });
        body.appendChild(g1);

        const sub = dsEl('p', 'ds-spec-desc', 'Couleurs métier des données (Santé, Pacing, Forme) — Clair / Sombre :');
        sub.style.marginTop = '14px';
        sub.style.marginBottom = '8px';
        body.appendChild(sub);

        const dataCols = [
          ['Cœur / FC / VO2', '--d-coeur', '#EC4899', '#F472B6'],
          ['VFC / Respiration', '--d-vfc', '#0891B2', '#22D3EE'],
          ['Sommeil / Repos', '--d-sommeil', '#6366F1', '#A5B4FC'],
          ['Allure / Forme', '--d-allure', '#0284C7', '#38BDF8'],
          ['Pas / Distance', '--d-pas', '#0D9488', '#2DD4BF'],
          ['Durée / Intensif', '--d-duree', '#2F55D4', '#6D8DF5'],
          ['Calories / Sympt.', '--d-calories', '#C026D3', '#E879F9'],
          ['Énergie / Récup.', '--d-energie', '#7C9A00', '#B5E61D'],
          ['Charge / Effort', '--d-charge', '#EA580C', '#FB923C'],
          ['Palier / Tolérance', '--d-palier', '#2F55D4', '#3B63E6'],
        ];
        const g2 = dsEl('div', 'ds-swatch-grid cols-5');
        dataCols.forEach((s) => {
          const card = dsEl('div', 'ds-swatch');
          const pair = dsEl('div', 'ds-swatch-pair');
          const h1 = dsEl('div', 'ds-swatch-half', s[2]);
          h1.style.background = s[2];
          h1.style.color = isLightHex(s[2]) ? '#171717' : '#ffffff';
          const h2 = dsEl('div', 'ds-swatch-half', s[3]);
          h2.style.background = s[3];
          h2.style.color = isLightHex(s[3]) ? '#171717' : '#ffffff';
          pair.appendChild(h1);
          pair.appendChild(h2);
          card.appendChild(pair);
          const m = dsEl('div', 'ds-swatch-meta');
          m.appendChild(dsEl('b', null, s[0]));
          m.appendChild(dsEl('code', null, s[1]));
          card.appendChild(m);
          g2.appendChild(card);
        });
        body.appendChild(g2);
      },
      challenges: [
        '<b>Proximité Ciel / Bleu / Cyan et Violet / Pourpre / Fuchsia</b> : sur un même graphe multi-séries, la distinction reste-t-elle nette pour un œil daltonien ?',
        '<b>Énergie citron vert (#7C9A00)</b> : proche visuellement du vert d’état (<code>--rk-vert</code>) sur de petits éléments — risque de confusion entre « énergie » et « état bon » ?',
      ],
    })
  );

  // 4. Typography Geist
  root.appendChild(
    dsSpec({
      title: 'Typographie — Geist & chiffres tabulaires',
      code: 'font-family: Geist · tnum 1',
      desc: 'Une seule police (Geist), graisses 500 / 600 / 700, chiffres tabulaires (tnum) activés partout pour l’alignement des tableaux et KPI.',
      render: (body) => {
        const scale = [
          ['2.5 rem', '700 · KPI Hero', '48 312 €', '2.2rem', 700],
          ['1.75 rem', '500 · rkBandeau', '1 240 €  ·  74 / 100', '1.75rem', 500],
          ['1.25 rem', '600 · Titre vue', 'Indice de récupération', '1.25rem', 600],
          ['1.05 rem', '600 · Lecture h4', 'Feu vert : journée normale possible', '1.05rem', 600],
          ['0.98 rem', '600 · Titre cadre', 'Prochains prélèvements', '0.98rem', 600],
          ['0.90 rem', '500 · Ligne / corps', 'Loyer appartement Rennes — virement mensuel', '0.90rem', 500],
          ['0.84 rem', '500 · Bouton / sous', 'jeu. 26 nov. · dans 9 jours · Box 2 recettes', '0.84rem', 500],
          ['0.74 rem', '600 · Libellé KPI', 'BODY BATTERY AU RÉVEIL · COMPTEUR 0 / 4', '0.74rem', 600],
          ['0.62 rem', '600 · Micro-axe', '15/11 · 22/11 · 29/11 · SEMAINE EN COURS', '0.62rem', 600],
        ];
        const list = dsEl('div', 'ds-type-list');
        scale.forEach((t) => {
          const r = dsEl('div', 'ds-type-row');
          r.appendChild(dsEl('div', 'ds-type-meta', t[0]));
          r.appendChild(dsEl('div', 'ds-type-meta', t[1]));
          const smp = dsEl('div', 'ds-type-sample', t[2]);
          smp.style.fontSize = t[3];
          smp.style.fontWeight = String(t[4]);
          smp.style.letterSpacing = parseFloat(t[3]) >= 1.2 ? '-0.025em' : '-0.005em';
          r.appendChild(smp);
          list.appendChild(r);
        });
        body.appendChild(list);
      },
      challenges: [
        '<b>Palier 0.62 rem (≈ 9,9 px)</b> : sous 11 px, la lisibilité sur écran externe ou mobile chute vite — faut-il relever le plancher à 0.70 rem (11,2 px) comme sur les axes SVG (11,5 px) ?',
        '<b>Graisse 500 des gros chiffres rkBandeau</b> : le chiffre 1.75 rem en graisse 500 vs 600/700 est-il assez affirmé par rapport aux titres de cartes ?',
      ],
    })
  );

  // 5. Radii, Shadows, Brand & Dates
  root.appendChild(
    dsSpec({
      title: 'Rayons, Ombres de relief, Marque & Dates',
      code: '--rk-relief* · --rk-creux · rkDateLeaf',
      desc: 'Échelle de rayons cohérente (7 → 18 px), les 5 jetons de relief/creux, le logo D en 3 tuiles et la règle unique de formatage des dates.',
      render: (body) => {
        body.appendChild(
          dsDualStage(
            (slot) => {
              const stack = dsEl('div', 'ds-col-stack');
              // Radii
              const rads = dsEl('div', 'ds-token-boxes');
              [
                ['7 px', 'Étiquette / badge', '7px'],
                ['11 px', 'Bouton / picto', '11px'],
                ['13 px', 'Panneau interne', '13px'],
                ['18 px', 'Cadre .rk-cadre', '18px'],
                ['999 px', 'Pilule / switch', '999px'],
              ].forEach((r) => {
                const b = dsEl('div', 'ds-token-box');
                const d = dsEl('div', 'ds-rad-demo');
                d.style.borderRadius = r[2];
                b.appendChild(d);
                b.appendChild(dsEl('code', null, r[0]));
                b.appendChild(dsEl('small', null, r[1]));
                rads.appendChild(b);
              });
              stack.appendChild(rads);

              // Shadows / surfaces
              const shs = dsEl('div', 'ds-mini-grid cols-3');
              [
                ['Relief cliquable', '--rk-relief-ombre-s', 'background:var(--rk-relief);border:1px solid var(--rk-relief-bord);box-shadow:var(--rk-relief-ombre-s)'],
                ['Creux (champ / rail)', '--rk-creux', 'background:var(--rk-cadre);border:1px solid var(--rk-bord);box-shadow:var(--rk-creux)'],
                ['Badge (non cliquable)', '--rk-badge-ombre', 'background:var(--rk-badge);box-shadow:var(--rk-badge-ombre)'],
              ].forEach((s) => {
                const box = dsEl('div', 'ds-token-box');
                const d = dsEl('div', 'ds-shadow-demo', s[0]);
                d.style.cssText = s[2];
                box.appendChild(d);
                box.appendChild(dsEl('code', null, s[1]));
                shs.appendChild(box);
              });
              stack.appendChild(shs);

              // Brand + Date rule
              const row = dsEl('div', 'ds-row');
              row.style.justifyContent = 'space-between';
              row.style.paddingTop = '8px';
              row.style.borderTop = '1px solid var(--rk-bord-2)';

              const brand = dsEl('div', 'ds-brand');
              brand.innerHTML = RK_BRAND_MARK + '<b>dashboard</b><span>perso</span>';
              row.appendChild(brand);

              const dateBox = dsEl('div', 'ds-row');
              dateBox.appendChild(rkDateLeaf('2026-11-26'));
              const dtTxt = dsEl('div');
              dtTxt.appendChild(dsEl('div', null, 'jeu. 26 nov. · dans 2 jours'));
              const dtSub = dsEl('small', null, 'Format texte unique (feuille 1× max / bloc)');
              dtSub.style.color = 'var(--rk-t3)';
              dtSub.style.fontSize = '0.72rem';
              dtTxt.appendChild(dtSub);
              dateBox.appendChild(dtTxt);
              row.appendChild(dateBox);

              stack.appendChild(row);
              slot.appendChild(stack);
            },
            { cadreBg: false }
          )
        );
      },
      challenges: [
        '<b>Rayons proches (10 / 11 / 12 / 13 / 14 px)</b> : simplifier vers 4 paliers stricts (<code>7 / 10 / 14 / 18 px</code>) réduirait les micro-écarts visuels entre champs, boutons et panneaux.',
        '<b>Feuille de calendrier</b> : elle reste blanche même en mode sombre (objet réel) — contraste fort en dark mode, est-ce souhaité ou trop lumineux ?',
      ],
    })
  );
}

/* ---------------- 02. CONTRÔLES & NAVIGATION ---------------- */
function mountControles(root) {
  // 1. Buttons
  root.appendChild(
    dsSpec({
      title: 'Boutons',
      code: 'rkButton · rkStepButtons · rkCrossButton',
      replaces: 'classes rk-btn… manuelles, .maison-btn, .rond isolé',
      desc: 'Un seul composant bouton : neutre par défaut (léger relief), bleu plein pour l’action principale unique d’une ligne, confirmation 4 s pour les actions sensibles.',
      render: (body) => {
        body.appendChild(
          dsDualStage((slot) => {
            const stack = dsEl('div', 'ds-col-stack');
            const r1 = dsEl('div', 'ds-row');
            r1.appendChild(rkButton('Action principale', { primary: true }));
            r1.appendChild(rkButton('Régler', {}));
            r1.appendChild(rkButton('Actualiser', {}));
            r1.appendChild(rkButton('Déverrouiller', { confirm: true }));
            stack.appendChild(r1);

            const r2 = dsEl('div', 'ds-row');
            r2.appendChild(rkButton('Désactivé', { disabled: true }));
            r2.appendChild(rkButton('Mini', { mini: true }));
            rkStepButtons({ labels: ['Précédent', 'Suivant'], onStep: () => {} }).forEach((arrow) =>
              r2.appendChild(arrow)
            );
            r2.appendChild(rkCrossButton('Fermer', () => {}));
            const loading = rkButton('Envoi…', { primary: true });
            loading.classList.add('charge');
            loading.disabled = true;
            r2.appendChild(loading);
            stack.appendChild(r2);

            slot.appendChild(stack);
          })
        );
      },
      challenges: [
        '<b>Action destructive</b> : le bouton « Confirmer ? » reste visuellement identique à un bouton neutre avant et pendant les 4 s — faut-il un accent discret ou un état armé distinct ?',
        '<b>Variante icône seule / rond</b> : cohérence de hauteur entre <code>.rk-btn</code> (36 px) et les flèches <code>rkStepButtons</code>.',
      ],
    })
  );

  // 2. Switches & Segmented controls
  root.appendChild(
    dsSpec({
      title: 'Interrupteurs & Segments',
      code: 'rkMiniSwitch · rkMiniSegments (.maison-switch · .rk-seg)',
      replaces: '.maison-switch écrits à la main, div.rk-seg manuels',
      desc: 'Interrupteur on/off à rail creux et encre (--rk-encre : noir en clair, blanc en sombre), toujours dernier à droite de sa ligne. Segments pour choisir entre 2 à 4 vues/périodes.',
      render: (body) => {
        body.appendChild(
          dsDualStage((slot) => {
            const stack = dsEl('div', 'ds-col-stack');

            const swRow = dsEl('div', 'ds-row');
            const mkSw = (lbl, opts) => {
              const g = dsEl('div', 'ds-row');
              g.style.gap = '7px';
              const s = rkMiniSwitch(opts);
              s.onclick = () => s.setOn(!s.classList.contains('on'));
              g.appendChild(s);
              const t = dsEl('small', null, lbl);
              t.style.color = 'var(--rk-t2)';
              t.style.fontSize = '0.76rem';
              g.appendChild(t);
              return g;
            };
            swRow.appendChild(mkSw('Éteint', { on: false, label: 'Éteint' }));
            swRow.appendChild(mkSw('Allumé', { on: true, label: 'Allumé' }));
            swRow.appendChild(mkSw('Mini On', { on: true, mini: true, label: 'Mini' }));
            const dis = rkMiniSwitch({ on: false, label: 'Désactivé' });
            dis.disabled = true;
            const gd = dsEl('div', 'ds-row');
            gd.style.gap = '7px';
            gd.appendChild(dis);
            const td = dsEl('small', null, 'Désactivé');
            td.style.color = 'var(--rk-t3)';
            td.style.fontSize = '0.76rem';
            gd.appendChild(td);
            swRow.appendChild(gd);
            stack.appendChild(swRow);

            const seg1 = rkMiniSegments(
              [
                { value: 'mois', label: 'Mois' },
                { value: 'semaine', label: 'Semaine' },
              ],
              'mois',
              () => {},
              { label: 'Période' }
            );
            const seg2 = rkMiniSegments(
              [
                { value: '7j', label: '7 j' },
                { value: '30j', label: '30 j' },
                { value: '12m', label: '12 mois' },
                { value: 'tout', label: 'Tout' },
              ],
              '30j',
              () => {},
              { label: 'Plage' }
            );
            stack.appendChild(seg1);
            stack.appendChild(seg2);

            slot.appendChild(stack);
          })
        );
      },
      challenges: [
        '<b>Interrupteur en mode sombre</b> : rail blanc (<code>--rk-encre: #fafafa</code>) avec bouton rond blanc — le contraste entre le bouton et le rail allumé est-il assez franc en dark mode ?',
        '<b>Segments .rk-seg</b> : en mode A1 (neutre en relief) vs A2 (pilule bleue), la sélection active saute-t-elle suffisamment aux yeux ?',
      ],
    })
  );

  // 3. Status badges, Gap text & Counters
  root.appendChild(
    dsSpec({
      title: 'États, Écarts & Compteurs',
      code: 'rkStatusBadge · rkGapText · .compte / .rk-badge',
      replaces: 'pilules et textes d’état colorés, pastilles d’état',
      desc: 'Texte neutre sans pilule, point ni couleur : gris, foncé et gras quand c’est urgent. Compteurs harmonisés sur la barre latérale (22×26 px min, jamais rouges).',
      render: (body) => {
        body.appendChild(
          dsDualStage((slot) => {
            const stack = dsEl('div', 'ds-col-stack');
            const r1 = dsEl('div', 'ds-row');
            r1.appendChild(rkStatusBadge('En ordre'));
            r1.appendChild(rkStatusBadge('Dans le budget', 'vert'));
            r1.appendChild(rkStatusBadge('En attente', 'bleu'));
            r1.appendChild(rkStatusBadge('Question', 'alerte'));
            r1.appendChild(rkStatusBadge('À recharger', 'rouge'));
            stack.appendChild(r1);

            const r2 = dsEl('div', 'ds-row');
            r2.appendChild(rkGapText('+74 €'));
            const c1 = dsEl('span', 'rk-badge', '3');
            c1.style.cssText = 'display:inline-flex;align-items:center;justify-content:center;min-width:26px;height:22px;padding:0 7px;border-radius:7px;font-size:.74rem;font-weight:600;background:var(--rk-badge);color:var(--rk-texte);box-shadow:var(--rk-badge-ombre)';
            const c2 = dsEl('span', 'compte', '2 / 5');
            c2.style.cssText = 'display:inline-flex;align-items:center;justify-content:center;min-width:26px;height:22px;padding:0 7px;border-radius:7px;font-size:.74rem;font-weight:600;background:var(--rk-badge);color:var(--rk-texte);box-shadow:var(--rk-badge-ombre)';
            r2.appendChild(c1);
            r2.appendChild(c2);
            stack.appendChild(r2);
            slot.appendChild(stack);
          })
        );
      },
      challenges: [
        '<b>Suppression des pastilles</b> : sans point coloré, les badges <code>En ordre</code>, <code>Dans le budget</code> et <code>En attente</code> ont un rendu quasiment identique — est-ce voulu pour rester calme ou perd-on le signal positif ?',
        '<b>Cohabitation avec <code>rkGapText</code></b> : vérifier que <code>.rk-ecart</code> n’affiche plus de pastille si la règle 3 est 100 % universelle.',
      ],
    })
  );

  // 4. Inputs, Selects & Links
  root.appendChild(
    dsSpec({
      title: 'Champs, Listes déroulantes & Liens',
      code: 'input · select · .rk-docs · .rk-lien',
      desc: 'Champs et listes déroulantes creux (--rk-creux, rayon 10 px, flèche dessinée alignée). Liens d’action en puce neutre à picto plein bleu (règle 9).',
      render: (body) => {
        body.appendChild(
          dsDualStage((slot) => {
            const stack = dsEl('div', 'ds-col-stack');
            const fr = dsEl('div', 'ds-form-row');
            const inp = dsEl('input', 'ds-input');
            inp.type = 'text';
            inp.placeholder = 'Rechercher un document, une routine…';
            const sel = dsEl('select', 'ds-select');
            ['Toutes les routines', 'Actualisation Dashboard', 'Tri des mails', 'Passage Outlook'].forEach((o) => {
              sel.appendChild(dsEl('option', null, o));
            });
            fr.appendChild(inp);
            fr.appendChild(sel);
            stack.appendChild(fr);

            const r2 = dsEl('div', 'ds-row');
            const docs = dsEl('div', 'rk-docs');
            const a1 = dsEl('a', null);
            a1.href = '#';
            a1.onclick = (e) => e.preventDefault();
            a1.appendChild(createIcon('navigation'));
            a1.appendChild(document.createTextNode('Itinéraire'));
            const a2 = dsEl('a', null);
            a2.href = '#';
            a2.onclick = (e) => e.preventDefault();
            a2.appendChild(createIcon('fichier'));
            a2.appendChild(document.createTextNode('Voir l’analyse'));
            docs.appendChild(a1);
            docs.appendChild(a2);
            r2.appendChild(docs);
            stack.appendChild(r2);

            slot.appendChild(stack);
          })
        );
      },
      challenges: [
        '<b>Contraste des champs creux en sombre</b> : <code>--rk-cadre</code> (#141414) sur <code>--rk-panneau</code> (#1B1B1B) est subtil — la zone éditable se distingue-t-elle assez vite ?',
        '<b>Puce d’action vs bouton neutre</b> : <code>.rk-docs a</code> et <code>rkButton</code> ont tous deux un fond blanc en relief avec picto bleu — faut-il unifier en un seul composant ?',
      ],
    })
  );

  // 5. Navigation: Tabs A1 vs A2 & Sidebar
  root.appendChild(
    dsSpec({
      title: 'Navigation — Onglets du haut (A1 vs A2) & Menu latéral',
      code: '.rk-onglets · nav.themes (A1 / rk-a2)',
      desc: 'Onglets du haut : A1 (retenu : texte neutre gras, picto plein bleu, trait bleu 3 px) comparé à A2 (option pastille bleue pleine). Menu latéral : bleu vif en clair, bleu nuit en sombre.',
      render: (body) => {
        body.appendChild(
          dsDualStage((slot, isDark) => {
            const stack = dsEl('div', 'ds-col-stack');
            // Tabs A1
            const lbl1 = dsEl('small', null, 'Onglets — Variante A1 (active par défaut)');
            lbl1.style.cssText = 'font-size:.7rem;color:var(--rk-t3);font-weight:600';
            stack.appendChild(lbl1);
            const t1 = dsEl('div', 'ds-tabs-bar');
            [
              ['accueil', 'Accueil', true],
              ['a-traiter', 'À traiter', false],
              ['foot', 'Sport', false],
              ['actu', 'Actu', false],
            ].forEach((tab) => {
              const b = dsEl('button');
              b.type = 'button';
              b.setAttribute('aria-selected', tab[2] ? 'true' : 'false');
              b.appendChild(createIcon(tab[0]));
              b.appendChild(document.createTextNode(tab[1]));
              b.onclick = () => {
                t1.querySelectorAll('button').forEach((x) => x.setAttribute('aria-selected', 'false'));
                b.setAttribute('aria-selected', 'true');
              };
              t1.appendChild(b);
            });
            stack.appendChild(t1);

            // Tabs A2 comparison
            const lbl2 = dsEl('small', null, 'Onglets — Variante A2 (alternative à challenger)');
            lbl2.style.cssText = 'font-size:.7rem;color:var(--rk-t3);font-weight:600;margin-top:4px';
            stack.appendChild(lbl2);
            const t2 = dsEl('div', 'ds-tabs-bar mode-a2');
            [
              ['accueil', 'Accueil', true],
              ['a-traiter', 'À traiter', false],
              ['foot', 'Sport', false],
            ].forEach((tab) => {
              const b = dsEl('button');
              b.type = 'button';
              b.setAttribute('aria-selected', tab[2] ? 'true' : 'false');
              b.appendChild(createIcon(tab[0]));
              b.appendChild(document.createTextNode(tab[1]));
              t2.appendChild(b);
            });
            stack.appendChild(t2);

            // Sidebar preview
            const sb = dsEl('div', 'ds-sidebar-preview' + (isDark ? ' dark-nav' : ''));
            sb.style.marginTop = '8px';
            const lg = dsEl('div', 'sb-logo');
            lg.innerHTML = RK_BRAND_MARK;
            sb.appendChild(lg);
            sb.appendChild(dsEl('div', 'sb-grp', 'Argent'));
            [
              ['finances', 'Finances', false, ''],
              ['budget', 'Budget', true, '2'],
              ['patrimoine', 'Patrimoine', false, ''],
              ['freelance', 'Freelance', false, '4'],
            ].forEach((it) => {
              const row = dsEl('div', 'sb-item' + (it[2] ? ' on' : ''));
              row.appendChild(createIcon(it[0]));
              row.appendChild(document.createTextNode(it[1]));
              if (it[3]) row.appendChild(dsEl('span', 'sb-cnt', it[3]));
              sb.appendChild(row);
            });
            stack.appendChild(sb);
            slot.appendChild(stack);
          })
        );
      },
      challenges: [
        '<b>Arbitrage A1 vs A2</b> : l’hésitation portait sur A1 (souligné 3 px) et A2 (pilule bleue pleine). En voyant les deux côte à côte en clair et sombre, laquelle tient le mieux sur mobile ?',
        '<b>Menu latéral bleu vif en clair</b> : forte saturation sur toute la hauteur gauche — cela met-il bien en valeur le contenu blanc ou vole-t-il l’attention aux graphiques ?',
      ],
    })
  );
}

/* ---------------- 03. CARTES, LISTES & FICHES ---------------- */
function mountConteneurs(root) {
  // 1. KPI Banner (standard + flat)
  root.appendChild(
    dsSpec({
      title: 'Bandeau de chiffres (rkBandeau)',
      code: 'rkKpiBanner(items, id) · .rk-kpis (+ .plat)',
      replaces: '.rk-pc-stat, .rk-ans-tete .val, blocKpis',
      desc: 'Composant canonique pour tout gros chiffre et toute case chiffre + note + mini-graphe. Première case accentuée (icône bleue), grille fluide par @container.',
      render: (body) => {
        const makeItems = () => [
          {
            libelle: 'Indice récupération',
            valeur: '86 / 100',
            note: '5 repères reposés',
            ico: 'pacing',
            teinte: 'd-energie',
            viz: rkApplyTint(rkMiniBars([72, 68, 81, 79, 85, 88, 86], { count: 7, position: 6 }), 'd-energie'),
          },
          {
            libelle: 'Cœur au repos',
            valeur: '52 bpm',
            note: 'Base 54 bpm · −3,7 %',
            ico: 'sante',
            teinte: 'd-coeur',
            viz: rkApplyTint(rkMiniSparkline([56, 55, 54, 55, 53, 52, 52]), 'd-coeur'),
          },
          {
            libelle: 'Épargne mois',
            valeur: '1 420 €',
            note: '+12,4 % vs oct.',
            ico: 'euro',
            teinte: 'rk-vert',
            viz: rkApplyTint(rkMiniProgress(78, '78 %', 'Objectif 1 800 €'), 'rk-vert'),
          },
          {
            libelle: 'Patrimoine net',
            valeur: '142 800 €',
            note: 'ETF · Crypto · Livrets',
            ico: 'patrimoine',
            teinte: 'rk-c-violet',
            viz: rkMiniShare(
              [
                { nom: 'ETF', valeur: 62, couleur: 'rk-c-violet' },
                { nom: 'Livrets', valeur: 26, couleur: 'rk-c-ciel' },
                { nom: 'Crypto', valeur: 12, couleur: 'rk-c-bleu' },
              ],
              100
            ),
          },
        ];

        body.appendChild(
          dsDualStage(
            (slot) => {
              const b = rkKpiBanner(makeItems(), 'forme');
              b.querySelectorAll('.rk-kpi').forEach((k) => k.classList.add('rk-vu'));
              slot.appendChild(b);
            },
            { stack: true }
          )
        );
      },
      challenges: [
        '<b>1re case teintée en gris cadre + icône bleue</b> : cette mise en avant systématique de la 1re case est-elle toujours pertinente quand les 4 indicateurs ont la même importance ?',
        '<b>Hauteur hétérogène des mini-visuels</b> : un <code>rkMiniShare</code> (anneau + légende 3 lignes) est plus haut qu’un <code>rkMiniProgress</code> — aligner le bas de chaque visuel est critique.',
      ],
    })
  );

  // 2. Card Frame + List Rows + Columns
  root.appendChild(
    dsSpec({
      title: 'Cadre de bloc, Lignes à filets & Colonnes',
      code: 'rkCardFrame · rkListRow · rkColumns / rkColumn',
      replaces: '.deux dans blocs, pr-pari, sp-cb, tk-file, li.pt',
      desc: 'Anatomie d’une carte (.rk-cadre gris + .rk-panneau blanc) contenant deux colonnes de listes à filets (ul.rk-liste) avec pictos, sujets colorés, valeurs, badges, boutons et chevrons ouvrables.',
      render: (body) => {
        const buildCard = () => {
          const ul1 = dsEl('ul', 'rk-liste');
          ul1.appendChild(
            rkListRow({
              picture: 'budget',
              title: 'Loyer & charges',
              subtitle: 'jeu. 26 nov. · dans 2 jours · Virement',
              trailing: dsEl('span', 'ag-lh', '980 €'),
              onOpen: () => {},
            })
          );
          ul1.appendChild(
            rkListRow({
              picture: 'courses',
              title: 'Drive Carrefour',
              subtitle: 'mer. 25 nov. · demain · 18 h 30',
              trailing: rkStatusBadge('À retirer', 'bleu'),
              onOpen: () => {},
              subject: 'courses',
              tint: 'rk-c-sarcelle',
            })
          );
          ul1.appendChild(
            rkListRow({
              picture: 'voiture',
              title: 'Révision annuelle',
              subtitle: 'lun. 28 déc. · ou dans 8 563 km',
              trailing: rkStatusBadge('À prévoir', 'ambre'),
              onOpen: () => {},
              subject: 'voiture',
              tint: 'rk-c-orange',
            })
          );

          const ul2 = dsEl('ul', 'rk-liste');
          const sw = rkMiniSwitch({ on: true, label: 'Alertes serveur' });
          sw.onclick = () => sw.setOn(!sw.classList.contains('on'));
          ul2.appendChild(
            rkListRow({
              picture: 'notifications',
              title: 'Alertes serveur',
              subtitle: '2 envoyées, 0 retenue en 7 jours',
              trailing: sw,
            })
          );
          ul2.appendChild(
            rkListRow({
              picture: 'refresh',
              title: 'Tri des mails',
              subtitle: 'Dernier passage 12 h 40 · 4 s',
              trailing: rkButton('Lancer', { mini: true }),
            })
          );
          ul2.appendChild(
            rkListRow({
              picture: 'rk-pilule',
              title: 'Stock pharmacie',
              subtitle: '9 jours restants · jusqu’au jeu. 3 déc.',
              trailing: rkButton('Confirmer', { primary: true, mini: true }),
              subject: 'pilule',
              tint: 'rk-c-violet',
            })
          );

          const cols = rkColumns(
            rkColumn('Échéances & suivi', ul1),
            rkColumn('Actions & contrôles', ul2, rkButton('Tout voir', { mini: true }))
          );
          const inner = dsEl('div', 'carte');
          inner.appendChild(cols);
          return rkCardFrame(inner, { block: { type: 'liste' }, title: 'Exemple de bloc canonique' });
        };

        body.appendChild(
          dsDualStage((slot) => slot.appendChild(buildCard()), { stack: true })
        );
      },
      challenges: [
        '<b>Double encadrement gris + blanc (<code>.rk-cadre</code> > <code>.rk-panneau</code>)</b> : cette signature visuelle inspirée de Ranketta crée une hiérarchie douce, mais mange 14 px de largeur utile sur mobile (390 px).',
        '<b>Chevron iOS sur ligne ouvrable</b> : le contraste du chevron gris sur mobile et en mode sombre est-il assez perceptible sans alourdir la liste ?',
      ],
    })
  );

  // 3. Reading / Analysis block
  root.appendChild(
    dsSpec({
      title: 'Lecture du jour (blocAnalyse) & Feu Pacing',
      code: 'renderAnalysisBlock(b) · rkStatusLightIcon',
      desc: 'Synthèse structurée d’une rubrique : titre avec feu en picto plein sur carré neutre (pause / pas / éclair), puis points alignés avec mini-visuel ou valeur à droite.',
      render: (body) => {
        const sampleBlock = {
          type: 'analyse',
          sur_titre: 'Lecture du jour',
          feu: 'vert',
          titre: 'Feu vert : journée normale possible',
          points: [
            {
              nom: 'Récupération',
              valeur: '86 / 100',
              sous: '5 repères dans tes valeurs reposées',
              ico: 'pacing',
              teinte: 'd-energie',
            },
            {
              nom: 'Charge 7 jours',
              valeur: '18 min',
              sous: 'Sous le seuil de 35 min/jour',
              ico: 'rk-jauge',
              teinte: 'd-charge',
            },
            {
              nom: 'Sommeil',
              valeur: '7 h 42',
              sous: 'Profond 1 h 18 · régularité stable',
              ico: 'lune',
              teinte: 'd-sommeil',
            },
            {
              nom: 'Journal',
              sous: 'Pas encore rempli ce matin',
              ico: 'notes',
              teinte: 'd-symptomes',
              action: { libelle: 'Remplir', cible: '#' },
            },
          ],
        };

        body.appendChild(
          dsDualStage(
            (slot) => {
              const stack = dsEl('div', 'ds-col-stack');
              const card = rkCardFrame(renderAnalysisBlock(sampleBlock), { block: sampleBlock, title: 'Lecture du jour' });
              stack.appendChild(card);

              // Show all 3 traffic light states
              const lights = dsEl('div', 'ds-row');
              lights.style.paddingTop = '6px';
              [
                ['vert', 'Feu vert (palier possible)'],
                ['orange', 'Feu orange (alléger)'],
                ['rouge', 'Feu rouge (repos)'],
              ].forEach((f) => {
                const g = dsEl('div', 'ds-row');
                g.style.gap = '7px';
                g.appendChild(rkStatusLightIcon(f[0]));
                const s = dsEl('small', null, f[1]);
                s.style.cssText = 'font-size:.76rem;color:var(--rk-t2);font-weight:500';
                g.appendChild(s);
                lights.appendChild(g);
              });
              stack.appendChild(lights);
              slot.appendChild(stack);
            },
            { stack: true }
          )
        );
      },
      challenges: [
        '<b>Passage grille 4 colonnes → liste sous 860 px</b> : en vue colonnes larges, l’absence de valeur sur le point « Journal » est compensée par le bouton — vérifier l’équilibre vertical entre chiffres et actions.',
        '<b>Pictos de feu (éclair / pas / pause)</b> : métaphore bien plus humaine qu’un feu tricolore, mais le sens « alléger = pas orange » est-il compris immédiatement sans légende ?',
      ],
    })
  );

  // 4. Sheets (rkFiche) + Short list + Empty state
  root.appendChild(
    dsSpec({
      title: 'Fiches (rkFiche), Listes coupées & États vides',
      code: 'rkOpenSheetModal · rkSheetRows · rkShortList · .vide',
      replaces: 'copies de rkLecteur, .rk-feuille',
      desc: 'Inspecteur structuré : en-tête sur la surface de la fiche (titre, ligne de contexte grise, croix ronde ; ni picto ni bandeau, filet au défilement seulement), grille métadonnées 2×2 + lignes clé-valeur à filets, pied scindé. Une liste longue finit par « Tout voir », qui ouvre la liste entière. État vide compact.',
      render: (body) => {
        const makeMockSheet = () => {
          const wrap = dsEl('div', 'ds-sheet-mock rk-fiche');
          const pan = dsEl('article', 'rk-lect-pan');
          const hd = dsEl('header', 'rk-f-tete');
          const tx = dsEl('div', 'rk-f-titres');
          tx.appendChild(dsEl('h2', null, 'Drive Carrefour'));
          tx.appendChild(dsEl('p', 'rk-f-contexte', 'Courses · Commande #4821'));
          const x = dsEl('button', 'rk-f-x');
          x.type = 'button';
          x.setAttribute('aria-label', 'Fermer');
          x.innerHTML = rkSvg(RK_GLYPHS.cross);
          hd.appendChild(tx);
          hd.appendChild(x);
          pan.appendChild(hd);

          const cp = dsEl('div', 'rk-fiche-corps');
          rkSheetRows(cp, SAMPLE_SHEET_ROWS());
          pan.appendChild(cp);

          const ft = dsEl('footer', 'rk-f-pied');
          ft.appendChild(rkButton('Voir le mail'));
          ft.appendChild(rkButton('Marquer retiré', { primary: true }));
          pan.appendChild(ft);
          wrap.appendChild(pan);
          return wrap;
        };

        body.appendChild(
          dsDualStage((slot) => {
            const stack = dsEl('div', 'ds-col-stack');
            stack.appendChild(makeMockSheet());

            // Short list + Empty state + live trigger
            const deliveries = ['Lundi', 'Mardi', 'Mercredi', 'Jeudi', 'Vendredi'];
            stack.appendChild(
              rkShortList({
                items: deliveries,
                build: (day) => rkListRow({ picture: 'colis', title: day, subtitle: 'Point relais' }),
                limit: 2,
                title: 'Livraisons',
              })
            );

            const empty = rkEmptyState('Aucun problème ouvert cette semaine');
            stack.appendChild(empty);

            const liveWrap = dsEl('div', 'ds-screen-only');
            liveWrap.appendChild(
              rkButton('Ouvrir la fiche en direct', {
                primary: true,
                mini: true,
                onClick: () => {
                  const acts = document.createDocumentFragment();
                  acts.appendChild(rkButton('Voir le mail', {}));
                  acts.appendChild(
                    rkButton('Compris', {
                      primary: true,
                      onClick: () => {
                        const m = document.getElementById('rk-lecteur');
                        if (m && m.__close) m.__close();
                      },
                    })
                  );
                  rkOpenSheetModal({
                    title: 'Drive Carrefour',
                    subtitle: 'Courses · Commande #4821',
                    fill: (zone) => rkSheetRows(zone, SAMPLE_SHEET_ROWS()),
                    footer: acts,
                  });
                },
              })
            );
            stack.appendChild(liveWrap);
            slot.appendChild(stack);
          })
        );
      },
      challenges: [
        '<b>Détection automatique du logo</b> : <code>rkOpenSheetModal</code> résout la marque depuis le titre/surtitre et bascule sur un picto B1 sinon — vérifier les cas ambigus (ex. libellés bancaires courts).',
        '<b>Passage mobile (bottom-sheet)</b> : le repère <code>Échap</code> se masque sous 860 px et la poignée apparaît — vérifier la lisibilité de la grille 2×2 sur 390 px.',
      ],
    })
  );
}

/* ---------------- 04. GRAPHIQUES & MINI-VISUELS ---------------- */
function mountGraphiques(root) {
  // 1. Donuts & Battery Rings
  root.appendChild(
    dsSpec({
      title: 'Anneaux (rkAnneau) & Anneaux Batteries',
      code: 'rkRenderDonut · renderBreakdownBlock · rkMiniRing · batteryRing',
      replaces: 'spAnneau, dvSemaine, btAnneau ancien, rkPart en barre',
      desc: 'Anneaux multi-parts modèle Budget : trait épais, bouts carrés (butt), aucune séparation sombre. Jauges Batteries : anneau fin 6,8 px à bouts arrondis (round) + médaillon central neutre.',
      render: (body) => {
        const donutData = {
          titre: 'Répartition des charges fixes',
          unite: '€',
          centre: '1 640 €',
          centre_sous: 'par mois',
          segments: [
            { nom: 'Logement', valeur: 980, couleur: 'rk-c-bleu' },
            { nom: 'Alimentation', valeur: 320, couleur: 'rk-c-sarcelle' },
            { nom: 'Voiture', valeur: 195, couleur: 'rk-c-orange' },
            { nom: 'Abonnements', valeur: 95, couleur: 'rk-c-violet' },
            { nom: 'Hors budget', valeur: 50, couleur: 'rk-hors-budget' },
          ],
        };
        const bats = [
          { nom: 'iPhone 16 Pro', court: 'iPhone', niveau: 82, charge: true, type: 'telephone', detail: '82 % en charge' },
          { nom: 'Garmin Fenix', court: 'Montre', niveau: 64, type: 'montre', detail: 'Relevé à 12 h 10' },
          { nom: 'AirPods Pro', court: 'AirPods', niveau: 18, alerte: 'ambre', type: 'casque' },
          { nom: 'Clavier Mac', court: 'Clavier', niveau: 7, alerte: 'rouge', type: 'clavier' },
        ];

        body.appendChild(
          dsDualStage((slot) => {
            const stack = dsEl('div', 'ds-col-stack');
            const c = dsEl('div', 'carte graphe');
            c.appendChild(rkRenderDonut(donutData, c));
            stack.appendChild(c);

            const progRow = dsEl('div', 'ds-row');
            progRow.style.paddingTop = '12px';
            progRow.style.borderTop = '1px solid var(--rk-bord-2)';
            progRow.style.justifyContent = 'space-around';
            [
              sportRenderRing({ done: 12, total: 34, label: '12', sublabel: 'sur 34', ariaLabel: 'Ligue 1 · Journée 12 sur 34' }),
              sportRenderRing({ done: 21, total: 23, label: '21', sublabel: 'sur 23', ariaLabel: 'F1 · Manche 21 sur 23' }),
              sportRenderRing({ done: 86, total: 100, label: '86', sublabel: '/ 100', ariaLabel: 'Récupération', color: 'd-energie' }),
            ].forEach((rg) => progRow.appendChild(rg));
            stack.appendChild(progRow);

            const sep = dsEl('div', 'bt-anneaux');
            sep.style.paddingTop = '12px';
            sep.style.borderTop = '1px solid var(--rk-bord-2)';
            bats.forEach((b) => sep.appendChild(batteryRing(b)));
            stack.appendChild(sep);

            slot.appendChild(stack);
          })
        );
      },
      challenges: [
        '<b>Bouts carrés sans séparateur</b> : très propre pour 3 à 5 parts, mais deux couleurs proches qui se touchent sans micro-espace de 1 px risquent-elles de se fondre ?',
        '<b>Anneaux Batteries</b> : anneau fin 6,8 px à bouts arrondis + médaillon central neutre — vérifier l’équilibre visuel sur mobile (74 px).',
      ],
    })
  );

  // 2. Vertical & Horizontal Bars
  root.appendChild(
    dsSpec({
      title: 'Barres verticales & Barres horizontales',
      code: 'renderBarsBlock (rkBarsSvg) · rkHorizontalBarsSvg',
      replaces: 'blocMuscu, blocIndice, blocBarresMois dessinés à la main',
      desc: 'Barres verticales simples ou empilées (avec prévisionnel pâle et gestion automatique de coupure d’échelle) et barres horizontales pour les classements et variations signées (+/- vert/rouge).',
      render: (body) => {
        const vBarData = {
          titre: 'Kilomètres par semaine',
          unite: 'km',
          empile: true,
          previsionnel_depuis: 5,
          categories: ['19/10', '26/10', '02/11', '09/11', '16/11', '23/11'],
          series: [
            { nom: 'Course', couleur: 'd-pas', valeurs: [14, 18, 12, 21, 16, 12] },
            { nom: 'Marche', couleur: 'd-allure', valeurs: [9, 7, 11, 8, 10, 6] },
          ],
        };
        const hBarData = {
          titre: 'Performance 3 mois',
          orientation: 'horizontale',
          unite: '%',
          categories: ['Bitcoin', 'MSCI World', 'Nasdaq-100', 'CAC 40', 'OR PEA'],
          valeurs: [24.2, 8.6, 5.1, -2.4, -4.8],
        };

        body.appendChild(
          dsDualStage((slot) => {
            const stack = dsEl('div', 'ds-col-stack');
            const b1 = renderBarsBlock(vBarData);
            const b2 = renderBarsBlock(hBarData);
            stack.appendChild(rkCardFrame(b1, { block: vBarData, title: 'Barres empilées + prévisionnel' }));
            stack.appendChild(rkCardFrame(b2, { block: hBarData, title: 'Barres horizontales signées' }));
            slot.appendChild(stack);
          })
        );
      },
      challenges: [
        '<b>Étiquettes sur mobile / cartes étroites</b> : le basculement automatique du nom au-dessus de la barre horizontale sous 45 % d’espace est malin — vérifier la hauteur totale quand il y a 8+ lignes.',
        '<b>Barres empilées sans valeurs au sommet</b> : à la lecture rapide, doit-on deviner le total ou afficher le total au-dessus de chaque colonne ?',
      ],
    })
  );

  // 3. Filled Line Charts & Market Sparklines
  root.appendChild(
    dsSpec({
      title: 'Courbes pleines (blocLignes) & Sparklines de cours',
      code: 'renderLinesBlock · sparkline',
      replaces: 'blocLigne (axe à zéro, courbe vide)',
      desc: 'Règle des courbes pleines : aire remplie en aplat léger jusqu’à la base, axe recadré sur les données, trous de mesure matérialisés en point gris (axe_jours). Cours en vert/rouge selon le sens.',
      render: (body) => {
        const lineData = {
          titre: 'Variabilité cardiaque, 14 nuits',
          unite: 'ms',
          axe_jours: true,
          repere: 68,
          series: [
            {
              nom: 'VFC',
              couleur: 'd-vfc',
              points: [
                ['2026-11-11', 64],
                ['2026-11-12', 69],
                ['2026-11-13', 71],
                ['2026-11-14', 66],
                ['2026-11-16', 74],
                ['2026-11-17', 76],
                ['2026-11-18', 72],
                ['2026-11-19', 70],
                ['2026-11-20', 75],
                ['2026-11-21', 78],
                ['2026-11-22', 74],
                ['2026-11-23', 79],
                ['2026-11-24', 81],
              ],
            },
          ],
        };
        const upSeries = [
          ['2026-08-24', 100], ['2026-09-07', 104], ['2026-09-21', 102],
          ['2026-10-05', 108], ['2026-10-19', 111], ['2026-11-02', 109], ['2026-11-24', 116],
        ];
        const downSeries = [
          ['2026-08-24', 112], ['2026-09-07', 110], ['2026-09-21', 113],
          ['2026-10-05', 107], ['2026-10-19', 105], ['2026-11-02', 106], ['2026-11-24', 101],
        ];

        body.appendChild(
          dsDualStage((slot) => {
            const stack = dsEl('div', 'ds-col-stack');
            stack.appendChild(rkCardFrame(renderLinesBlock(lineData), { block: lineData, title: 'VFC 14 nuits (trou le 15/11 + repère 68 ms)' }));

            const spRow = dsEl('div', 'ds-mini-grid');
            [
              ['MSCI World (3 mois)', '+16,0 %', 'hausse', upSeries],
              ['CAC 40 (3 mois)', '−9,8 %', 'baisse', downSeries],
            ].forEach((m) => {
              const cell = dsEl('div', 'ds-mini-cell cote ' + m[2]);
              const hd = dsEl('div', 'ds-mini-cell-t');
              hd.appendChild(dsEl('span', null, m[0]));
              const v = dsEl('b', null, m[1]);
              v.style.color = m[2] === 'hausse' ? 'var(--rk-vert)' : 'var(--rk-rouge)';
              hd.appendChild(v);
              cell.appendChild(hd);
              const sp = sparkline(m[3]);
              sp.style.setProperty('--serie-1', m[2] === 'hausse' ? 'var(--rk-vert)' : 'var(--rk-rouge)');
              sp.style.width = '100%';
              sp.style.height = '44px';
              cell.appendChild(sp);
              spRow.appendChild(cell);
            });
            stack.appendChild(spRow);
            slot.appendChild(stack);
          })
        );
      },
      challenges: [
        '<b>Jour manquant en point gris à la moyenne</b> : un œil non averti peut-il lire ce point comme une mesure réelle dans la moyenne plutôt qu’une absence de relevé ?',
        '<b>Aire pleine sur courbes recadrées</b> : quand l’axe Y ne part pas de zéro, l’aire remplie amplifie visuellement les petites variations — est-ce un atout de lisibilité ou un biais ?',
      ],
    })
  );

  // 4. Mini-visuals gallery (for rkBandeau cells)
  root.appendChild(
    dsSpec({
      title: 'Mini-visuels de cases (rkBandeau)',
      code: 'rkMiniBars · rkMiniSparkline · rkMiniProgress · rkMiniRange · rkMiniShare · rkMiniWeek',
      replaces: 'rkPcMini, rkPcTendance, rcMini, rkBarresB, vtJauge, syJauge',
      desc: 'Toute la panoplie de micro-graphiques qui occupent le bas d’une case rkBandeau, chacun dans la couleur de sa donnée.',
      render: (body) => {
        const mkBox = (title, fnName, colorVar, node) => {
          const box = dsEl('div', 'ds-mini-cell rk-vu');
          if (colorVar) box.style.setProperty('--t', 'var(--' + colorVar + ')');
          const hd = dsEl('div', 'ds-mini-cell-t');
          hd.appendChild(dsEl('span', null, title));
          hd.appendChild(dsEl('code', null, fnName));
          box.appendChild(hd);
          if (node) {
            node.classList.add('rk-vu');
            box.appendChild(node);
          }
          return box;
        };

        body.appendChild(
          dsDualStage(
            (slot) => {
              const grid = dsEl('div', 'ds-mini-grid cols-3');
              grid.appendChild(
                mkBox(
                  'Barres + forts + seuil',
                  'rkMiniBars',
                  'd-charge',
                  rkMiniBars([12, 8, 38, 15, 10, 42, 19, 14], { count: 8, position: 7, strong: [false, false, true, false, false, true, false, false], threshold: 30 })
                )
              );
              grid.appendChild(
                mkBox(
                  'Courbe passé / avenir',
                  'rkMiniSparkline',
                  'rk-bleu',
                  rkMiniSparkline([100, 94, 88, 81, 75, 68, 60, 52, 44], 5)
                )
              );
              grid.appendChild(
                mkBox(
                  'Progression',
                  'rkMiniProgress',
                  'd-duree',
                  rkMiniProgress(68, '68 %', '17 / 25 jours')
                )
              );
              grid.appendChild(
                mkBox(
                  'Position dans plage',
                  'rkMiniRange',
                  'd-vfc',
                  rkMiniRange(74, 62, 82, { leftText: 'plage 62 à 82 ms' })
                )
              );
              grid.appendChild(
                mkBox(
                  'Mini-semaine Forme',
                  'rkMiniWeek',
                  'rk-bleu',
                  rkMiniWeek([
                    { jour: 'L', seance: 'Course', cat: 'cardio', fait: true },
                    { jour: 'M', seance: null },
                    { jour: 'M', seance: 'Renfo', cat: 'muscu', fait: true },
                    { jour: 'J', seance: 'Course', cat: 'cardio', passe: true },
                    { jour: 'V', seance: 'Renfo', cat: 'muscu', auj: true },
                    { jour: 'S', seance: null },
                    { jour: 'D', seance: 'Course', cat: 'cardio' },
                  ])
                )
              );
              slot.appendChild(grid);
            },
            { stack: true }
          )
        );
      },
      challenges: [
        '<b>Cohérence de hauteur</b> : ces 6 mini-visuels vont de 22 px (<code>rkMiniProgress</code>) à 44 px (<code>rkMiniBars</code>) — standardiser une hauteur de boîte commune (ex. 40 px) alignerait parfaitement les rangées de bandeaux.',
        '<b>Mini-semaine (<code>rkMiniWeek</code>)</b> : beaucoup d’encodages visuels simultanés (plein, creux, contour, gris, orange/violet, rond bleu aujourd’hui) — lisible sans infobulle ?',
      ],
    })
  );
}

/* ---------------- 05. PICTOS, MARQUES & EXCEPTIONS ---------------- */
function mountPictos(root) {
  // 1. Full Icon Library
  root.appendChild(
    dsSpec({
      title: 'Bibliothèque complète des pictogrammes pleins (B1 · Phosphor 2.1.1)',
      code: 'createIcon(nom) · ICONS + FILLED_ICONS',
      replaces: 'pictos au trait (avec trou), RK_I / rkSvg anciens',
      desc: 'Tous les pictogrammes enregistrés dans le gabarit, rendus tels quels sur le carré neutre canonique (--rk-relief).',
      allowBreak: true,
      render: (body) => {
        const names = Array.from(new Set(Object.keys(FILLED_ICONS).concat(Object.keys(ICONS)))).sort();
        const info = dsEl('p', 'ds-spec-desc', names.length + ' pictogrammes disponibles (' + Object.keys(FILLED_ICONS).length + ' versions pleines B1).');
        info.style.marginBottom = '10px';
        body.appendChild(info);

        const grid = dsEl('div', 'ds-icons-grid');
        names.forEach((nom) => {
          const tile = dsEl('div', 'ds-icon-tile');
          const sq = dsEl('div', 'ds-icon-sq');
          sq.appendChild(createIcon(nom));
          tile.appendChild(sq);
          tile.appendChild(dsEl('code', null, nom));
          grid.appendChild(tile);
        });
        body.appendChild(grid);
      },
      challenges: [
        '<b>Homogénéité de nommage</b> : mélange de noms français (<code>voiture</code>, <code>lune</code>), anglais (<code>sun</code>, <code>cloud</code>, <code>sparkles</code>) et préfixés (<code>rk-pilule</code>, <code>vt-clim</code>, <code>nt-coche</code>).',
        '<b>Couverture B1</b> : vérifier que les quelques icônes encore présentes uniquement dans <code>ICONS</code> (au trait) reçoivent leur double plein Phosphor.',
      ],
    })
  );

  // 2. Exception 1: Télécommande & Voiture
  root.appendChild(
    dsSpec({
      title: 'Exception 1 — Télécommande & Voiture (pictos colorés par objet)',
      code: 'data-obj · --rk-o-*',
      exception: true,
      desc: 'Seul endroit où les pictos quittent le bleu : chaque objet/ambiance prend sa couleur (--rk-o-lampe, --rk-o-tele, --rk-o-son, --rk-o-ciel, --rk-o-nuit). Allumé = rond en aplat coloré, picto blanc ; carte toujours neutre (règle 2).',
      render: (body) => {
        body.appendChild(
          dsDualStage((slot) => {
            const g = dsEl('div', 'ds-rem-grid');
            [
              ['Lampe salon', 'Allumée · 80 %', 'maison', 'lampe', true],
              ['Apple TV', 'En veille', 'tv', 'tele', false],
              ['HomePod', 'Lecture en cours', 'enceinte', 'son', true],
              ['Climatisation', 'Préchauffage 21 °C', 'vt-clim', 'ciel', true],
              ['Mode Nuit', 'Scène disponible', 'lune', 'nuit', false],
              ['Portes', 'Verrouillées', 'vt-cadenas', 'son', false],
            ].forEach((it) => {
              const card = dsEl('div', 'ds-rem-card' + (it[4] ? ' on' : ''));
              card.dataset.obj = it[3];
              const ic = dsEl('div', 'ds-rem-ic');
              ic.appendChild(createIcon(it[2]));
              card.appendChild(ic);
              const tx = dsEl('div');
              tx.appendChild(dsEl('b', null, it[0]));
              tx.appendChild(dsEl('small', null, it[1]));
              card.appendChild(tx);
              g.appendChild(card);
            });
            slot.appendChild(g);
          })
        );
      },
      challenges: [
        '<b>Rond plein vs carré neutre</b> : dans Télécommande/Voiture, les pictos sont dans des ronds alors qu’ailleurs ils sont dans des carrés arrondis 11 px — est-ce une différenciation utile (domotique/iOS Home) ou une incohérence ?',
      ],
    })
  );

  // 3. Exception 2: Budget façon Bankin' + Agenda blue solid
  root.appendChild(
    dsSpec({
      title: 'Exceptions 2 & 3 — Budget façon Bankin’ & Rendez-vous Agenda',
      code: '.bk-rond · .ds-rdv',
      exception: true,
      desc: 'Budget Bankin’ : ronds colorés pleins sous picto blanc, montants vert/rouge adoucis. Agenda/Dossier : rendez-vous en aplat --rk-bleu à texte blanc.',
      render: (body) => {
        body.appendChild(
          dsDualStage((slot) => {
            const stack = dsEl('div', 'ds-col-stack');

            // Bankin colored category circles
            const cats = dsEl('div', 'ds-bk-cats');
            [
              ['Alimentation', '342 € / 380 €', 'rk-assiette', 'var(--rk-c-sarcelle)', 'var(--bk-ok)'],
              ['Sorties', '214 € / 180 €', 'sparkles', 'var(--rk-c-rose)', 'var(--bk-trop)'],
              ['Transport', '78 € / 120 €', 'voiture', 'var(--rk-c-orange)', 'var(--bk-ok)'],
            ].forEach((c) => {
              const item = dsEl('div', 'ds-bk-cat');
              const rd = dsEl('div', 'ds-bk-rond');
              rd.style.background = c[3];
              rd.appendChild(createIcon(c[2]));
              item.appendChild(rd);
              const tx = dsEl('div', 'ds-bk-cat-tx');
              tx.appendChild(dsEl('b', null, c[0]));
              const sm = dsEl('small', null, c[1]);
              sm.style.color = c[4];
              tx.appendChild(sm);
              item.appendChild(tx);
              cats.appendChild(item);
            });
            stack.appendChild(cats);

            // Agenda solid blue appointment exception
            const rdv = dsEl('div', 'ds-rdv-chip');
            rdv.appendChild(rkDateLeaf('2026-11-27', 'mini'));
            const rtx = dsEl('div');
            rtx.appendChild(dsEl('b', null, 'Rendez-vous médecin — Dr Martin'));
            rtx.appendChild(dsEl('small', null, 'ven. 27 nov., 14 h 30 · 18 min en voiture'));
            rdv.appendChild(rtx);
            stack.appendChild(rdv);

            slot.appendChild(stack);
          })
        );
      },
      challenges: [
        '<b>Cohérence inter-rubriques</b> : le Budget Bankin’ assume 3 écarts à la charte (ronds colorés pleins, montants verts/rouges, sous-cartes) — le visiteur ressent-il une rupture ou un bénéfice métier immédiat ?',
      ],
    })
  );
}

/* ---------------- 06. SYNTHÈSE & MATRICE ---------------- */
function mountSynthese(root) {
  root.appendChild(
    dsSpec({
      title: 'Matrice Canonique vs Déprécié (Catalogue de référence)',
      code: 'audit_design.py',
      desc: 'Synthèse des 16 familles canoniques et des classes/fonctions héritées à ne plus utiliser dans aucun nouveau code.',
      allowBreak: true,
      render: (body) => {
        const rows = [
          ['Cadre de bloc', 'rkCadre + .carte plate', 'Tout bloc de build_site.py', '.deux dans blocs, .rk-sc-l.deux'],
          ['Chiffres / KPI', 'rkBandeau (+ .plat)', 'Gros chiffres + mini-graphes', '.rk-pc-stat, blocKpis'],
          ['Lignes de liste', 'rkLigne (ul.rk-liste)', 'Toute liste à filets', 'pr-pari, sp-cb, tk-file, li.pt'],
          ['Colonnes', 'rkColonnes / rkColonne', 'Deux listes côte à côte', '.deux'],
          ['Boutons', 'rkButton (.rk-btn)', 'Tout bouton', 'rk-btn… manuels, .maison-btn'],
          ['Flèches', 'rkStepButtons', 'Mois, semaine, carrousel, vues', 'caractères ‹ ›, .fleche'],
          ['Croix', 'rkCrossButton', 'Fermer, retirer', '.rk-lect-x, .tache-x'],
          ['Rien à montrer', 'rkEmptyState', 'Carte ou liste sans contenu', '.rk-pc-vide'],
          ['États', 'rkStatusBadge (.rk-etat)', 'Tout état / alerte (texte neutre)', 'pilules, textes colorés, pastilles'],
          ['Fiches', 'rkFiche / rkFicheLignes', 'Détail en modale / bottom-sheet', 'copies de rkLecteur, .rk-feuille'],
          ['Interrupteur', 'rkMiniSwitch (.maison-switch)', 'Tout on/off (dernier à droite)', '.maison-switch manuels'],
          ['Segments', 'rkMiniSegments (.rk-seg)', 'Choix 2 à 4 valeurs / vues', 'div.rk-seg manuels'],
          ['Anneaux', 'rkAnneau / rkMiniRing', 'Parts, jauges rondes, batteries', 'spAnneau, dvSemaine, rkPart barre'],
          ['Barres', 'rkBarsSvg / rkBarresHSvg', 'Périodes & classements', 'blocMuscu, blocIndice manuels'],
          ['Courbes', 'blocLignes (aire pleine)', 'Séries temporelles journalières', 'blocLigne (axe 0, vide)'],
          ['Mini-graphes', 'rkMiniBars / rkMiniSparkline', 'Bas d’une case rkBandeau', 'rkPcMini, rcMini, rkBarresB'],
          ['Progression', 'rkMiniProgress / rkMiniRange', 'Barre d’avancement, plage', 'vtJauge, syJauge'],
          ['Pictos & Logos', 'createIcon (B1) / rkLogo', 'Pictos pleins, marques', 'RK_I / rkSvg au trait'],
        ];
        const tbl = dsEl('table', 'ds-matrix');
        const thead = dsEl('thead');
        const hr = dsEl('tr');
        ['Famille', 'Composant canonique', 'Usage', 'Remplace (déprécié)'].forEach((h) => hr.appendChild(dsEl('th', null, h)));
        thead.appendChild(hr);
        tbl.appendChild(thead);
        const tbody = dsEl('tbody');
        rows.forEach((r) => {
          const tr = dsEl('tr');
          tr.appendChild(dsEl('td', null, r[0]));
          const c2 = dsEl('td');
          c2.appendChild(dsEl('code', null, r[1]));
          tr.appendChild(c2);
          tr.appendChild(dsEl('td', null, r[2]));
          tr.appendChild(dsEl('td', 'dep', r[3]));
          tbody.appendChild(tr);
        });
        tbl.appendChild(tbody);
        body.appendChild(tbl);
      },
      challenges: [
        '<b>5 axes prioritaires pour une session de challenge externe</b> : (1) Lisibilité des alertes sans pastille ni fond teinté ; (2) Arbitrage définitif A1 vs A2 ; (3) Plancher typographique (0.62 rem → 0.70 rem ?) ; (4) Unification des hauteurs de mini-visuels dans <code>rkBandeau</code> ; (5) Cohérence des exceptions (Budget Bankin’ & Télécommande) face à la sobriété du reste du Dashboard.',
      ],
    })
  );
}

function isLightHex(hex) {
  const h = hex.replace('#', '');
  const r = parseInt(h.substring(0, 2), 16);
  const g = parseInt(h.substring(2, 4), 16);
  const b = parseInt(h.substring(4, 6), 16);
  return (r * 299 + g * 587 + b * 114) / 1000 > 155;
}

window.DS_MOUNT = function (sections) {
  document.body.classList.add('rk', 'ds-doc');
  document.documentElement.classList.add('rk-pret');
  const root = document.getElementById('ds-root');
  if (!root) return;
  const multi = sections.length > 1;
  const map = {
    fondations: ['01', 'Fondations, Règles & Tokens', mountFondations],
    controles: ['02', 'Contrôles, Boutons & Navigation', mountControles],
    conteneurs: ['03', 'Conteneurs, Bandeaux, Listes & Fiches', mountConteneurs],
    graphiques: ['04', 'Graphiques & Mini-visuels', mountGraphiques],
    pictos: ['05', 'Pictogrammes, Marques & Exceptions', mountPictos],
    synthese: ['06', 'Synthèse & Matrice de migration', mountSynthese],
  };
  sections.forEach((key, idx) => {
    const entry = map[key];
    if (!entry) return;
    if (multi) root.appendChild(dsChapterHeader(entry[0], entry[1], idx > 0));
    entry[2](root);
  });

  // Topbar interactive controls
  const thBtn = document.getElementById('ds-toggle-theme');
  if (thBtn) {
    thBtn.onclick = () => {
      const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
      document.documentElement.dataset.theme = next;
      thBtn.textContent = next === 'dark' ? 'Mode clair' : 'Mode sombre';
    };
  }
  const acBtn = document.getElementById('ds-toggle-accent');
  if (acBtn) {
    acBtn.onclick = () => {
      const on = document.body.classList.toggle('rk-a2');
      acBtn.textContent = on ? 'Accent : A2' : 'Accent : A1';
    };
  }

  window.__DS_READY__ = true;
};
