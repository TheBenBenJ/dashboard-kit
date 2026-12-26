(zone) => {
  const legacy = ['maison-switch', 'pr-pari', 'sp-cb', 'tk-file', 'rk-feuille', 'rk-pc-stat', 'vg-gros'];
  const found = new Set();
  document.querySelectorAll(legacy.map((name) => zone + ' .' + name).join(', ')).forEach((node) => {
    const name = legacy.find((candidate) => node.classList.contains(candidate));
    // rkMiniSwitch builds the canonical switch with this class and its `setOn` method: only a hand-built one is legacy
    if (name === 'maison-switch' && typeof node.setOn === 'function') return;
    found.add('deprecated component: .' + name);
  });
  return [...found];
}
