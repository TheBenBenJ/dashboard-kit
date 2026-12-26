const BUTTON_CONFIRM_LABEL = 'Confirmer ?';
const BUTTON_CONFIRM_WINDOW_MS = 4000;
const DATE_LEAF_NOON = 'T12:00:00';
const DATE_LEAF_ISO_DAY_CHARS = 10;
function rkButtonRunClick(button, options, event) {
  if (!options.onClick) return;
  const result = options.onClick(button, event);
  if (!result || !result.then) return;
  button.classList.add('charge');
  button.disabled = true;
  const settle = () => {
    button.classList.remove('charge');
    button.disabled = false;
  };
  result.then(settle, settle);
}
function rkButton(label, options = {}) {
  const button = el(
    options.href ? 'a' : 'button',
    'rk-btn' +
      (options.primary ? ' bleu' : '') +
      (options.round ? ' rond' : '') +
      (options.mini ? ' mini' : ''),
    label
  );
  let armed = false;
  if (options.href) {
    button.href = options.href;
    if (options.target) {
      button.target = options.target;
      button.rel = 'noopener';
    }
  } else button.type = options.type || 'button';
  if (options.ariaLabel) button.setAttribute('aria-label', options.ariaLabel);
  if (options.disabled) button.disabled = true;
  if (options.domain && typeof rkApplyBrandBadge === 'function') {
    const badge = el('i', 'rk-btn-ic');
    if (options.icon) badge.appendChild(createIcon(options.icon));
    rkApplyBrandBadge(badge, label, { domain: options.domain });
    button.insertBefore(badge, button.firstChild);
  } else if (options.icon) {
    button.insertBefore(createIcon(options.icon), button.firstChild);
  }
  button.onclick = (event) => {
    if (options.confirm && !armed) {
      armed = true;
      button.textContent = BUTTON_CONFIRM_LABEL;
      setTimeout(() => {
        armed = false;
        if (button.textContent === BUTTON_CONFIRM_LABEL) button.textContent = label;
      }, BUTTON_CONFIRM_WINDOW_MS);
      return;
    }
    armed = false;
    rkButtonRunClick(button, options, event);
  };
  return button;
}
function rkPaintBackdrop(element, url, options = {}) {
  if (!element) return;
  const value = url ? 'url(' + JSON.stringify(String(url)) + ')' : 'none';
  element.classList.toggle('rk-fond-img', !!url);
  element.classList.toggle('rk-fond-logo', !!(url && options.logo));
  element.classList.toggle('rk-fond-lueur', !!(url && options.glow));
  element.classList.toggle('rk-fond-lueur-encre', !!(url && options.glow?.ink));
  if (element.style.getPropertyValue('--rk-fond-img') !== value)
    element.style.setProperty('--rk-fond-img', value);
}
function rkPaintGlow(card, brand) {
  const glow = RK_GLOWS[brand];
  rkPaintBackdrop(card, glow.image, { logo: true, glow });
}
(() => {
  const originalFetch = window.fetch;
  let pending = 0;
  let bar = null;
  if (!originalFetch) return;
  window.fetch = function (input, init) {
    const isWrite = init && init.method && init.method.toUpperCase() !== 'GET';
    if (!isWrite) return originalFetch.apply(this, arguments);
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'rk-filet';
      document.body.appendChild(bar);
    }
    pending++;
    document.body.classList.add('rk-occupe');
    const release = () => {
      if (--pending <= 0) {
        pending = 0;
        document.body.classList.remove('rk-occupe');
      }
    };
    const request = originalFetch.apply(this, arguments);
    request.then(release, release);
    return request;
  };
})();
function rkDateLeaf(isoDate, className) {
  const date = new Date(String(isoDate).slice(0, DATE_LEAF_ISO_DAY_CHARS) + DATE_LEAF_NOON);
  const leaf = el('div', 'ds-date' + (className ? ' ' + className : ''));
  leaf.appendChild(el('small', null, RK_DAYS_SHORT[date.getDay()]));
  leaf.appendChild(el('b', null, String(date.getDate())));
  leaf.appendChild(el('small', null, RK_MONTHS_SHORT[date.getMonth()]));
  return leaf;
}
function rkGapText(text) {
  return el('span', 'rk-ecart', text);
}
function rkStatusBadge(text, tone) {
  const badge = el('span', 'rk-etat', text);
  if (tone) badge.dataset.ton = tone;
  return badge;
}
function rkListRow(options) {
  const { picture, title, subtitle, trailing, onOpen } = options;
  const row = el('li', 'rk-li');
  const textBox = el('div', 'rk-li-tx');
  if (options.className)
    String(options.className)
      .split(' ')
      .forEach((cssClass) => {
        if (cssClass) row.classList.add(cssClass);
      });
  if (options.subject) {
    row.dataset.sujet = options.subject;
    row.style.setProperty('--rk-sujet', 'var(--' + (options.tint || 'rk-bleu') + ')');
  }
  if (options.photo) {
    const frame = el('i', 'rk-li-photo');
    frame.appendChild(options.photo);
    row.appendChild(frame);
  } else if (picture != null) {
    const iconBox = el('i', 'rk-li-pic');
    iconBox.appendChild(picture.nodeType ? picture : createIcon(picture));
    if (options.logo) iconBox.classList.add('rk-a-logo');
    row.appendChild(iconBox);
  }
  if (options.kicker) textBox.appendChild(el('span', 'rk-li-kicker', options.kicker));
  if (options.href) textBox.appendChild(rkRowLink(options.href, title));
  else if (title && title.nodeType) textBox.appendChild(title);
  else textBox.appendChild(el('b', null, title));
  if (subtitle) textBox.appendChild(subtitle.nodeType ? subtitle : el('small', null, subtitle));
  if (options.body) {
    (options.body.forEach ? options.body : [options.body]).forEach((node) => {
      if (node) textBox.appendChild(node);
    });
  }
  row.appendChild(textBox);
  if (trailing) {
    const trailingBox = el('div', 'rk-li-dr');
    (trailing.forEach ? trailing : [trailing]).forEach((node) => {
      if (node) trailingBox.appendChild(node);
    });
    row.appendChild(trailingBox);
  }
  if (options.href) row.classList.add('ouvrable');
  if (onOpen) rkMakeFocusableAction(row, onOpen);
  if (options.tone) {
    row.dataset.ton = options.tone;
    rkStatusDot(row);
  }
  return row;
}
function rkRowLink(href, title) {
  const heading = el('b');
  const link = el('a', 'rk-li-link', title);
  link.href = href;
  link.target = '_blank';
  link.rel = 'noopener';
  heading.appendChild(link);
  return heading;
}
function rkRowAction(name, options) {
  const button = rkButton('', {
    ...options,
    target: options.href ? '_blank' : undefined,
    round: true,
    mini: true,
    ariaLabel: name,
  });
  button.classList.add('rk-li-act');
  button.title = name;
  return button;
}
function rkStatusDot(row) {
  const titleEl = row.querySelector('.rk-li-tx b');
  if (titleEl && !titleEl.querySelector('.rk-lc-etat'))
    titleEl.insertBefore(el('i', 'rk-lc-etat'), titleEl.firstChild);
  return row;
}
function rkMakeFocusableAction(node, onOpen) {
  node.classList.add('ouvrable');
  if (node.classList.contains('rk-li') && !node.querySelector('.rk-li-chev'))
    node.appendChild(createIcon('chevron', 'rk-li-chev'));
  node.tabIndex = 0;
  node.setAttribute('role', 'button');
  node.onclick = onOpen;
  node.onkeydown = (event) => {
    if (event.target === node && (event.key === 'Enter' || event.key === ' ')) {
      event.preventDefault();
      onOpen();
    }
  };
  return node;
}
function rkColumns() {
  const columns = el('div', 'rk-cols');
  [].slice.call(arguments).forEach((node) => {
    if (node) columns.appendChild(node);
  });
  return columns;
}
function rkColumn(title, list, action) {
  const section = el('section', 'rk-col');
  const titleBar = el('div', 'rk-col-t');
  titleBar.appendChild(el('b', null, title));
  if (action) titleBar.appendChild(action);
  section.appendChild(titleBar);
  section.appendChild(list);
  return section;
}
function rkViewPagerStored(storageKey) {
  try {
    return sessionStorage.getItem(storageKey);
  } catch (storageError) {
    return null;
  }
}
function rkViewPager(views, { storageKey }) {
  const nav = el('div', 'rk-vues-nav');
  const stage = el('div', 'rk-vues');
  const storedKey = rkViewPagerStored(storageKey);
  let current = Math.max(
    0,
    views.findIndex((view) => view.key === storedKey)
  );
  const neighbour = (step) => (current + step + views.length) % views.length;
  const arrows = rkStepButtons({
    labels: ['', ''],
    onStep: (step) => {
      current = neighbour(step);
      update();
      try {
        sessionStorage.setItem(storageKey, views[current].key);
      } catch (storageError) {}
    },
  });
  nav.append(...arrows);
  function update() {
    views.forEach(({ node }, index) => {
      node.classList.toggle('cachee', index !== current);
      node.inert = index !== current;
    });
    [-1, 1].forEach((step, index) => {
      arrows[index].setAttribute('aria-label', 'Voir ' + views[neighbour(step)].label);
    });
  }
  views.forEach(({ node }) => {
    stage.appendChild(node);
  });
  update();
  return { nav, stage };
}
function rkFillWeekDays(track, days) {
  track.classList.add('rk-seg', 'rk-week-days');
  days.forEach((day, index) => {
    const node = track.children[index];
    const icon = el('i', 'rk-week-day-ico');
    icon.appendChild(createIcon(day.icon, day.iconClass || ''));
    if (day.today) node.setAttribute('aria-current', 'date');
    node.replaceChildren(
      icon,
      el('small', null, day.day),
      el('b', null, day.num),
      el('span', null, day.label)
    );
  });
  return track;
}
