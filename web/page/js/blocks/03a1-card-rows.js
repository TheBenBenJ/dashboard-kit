function cardRow(cards, variant) {
  const present = cards.filter(Boolean);
  if (!present.length) return null;
  const isPair = present.length > 1;
  const row = el(
    'div',
    'pc-row' + (isPair ? ' pair' : '') + (isPair && variant ? ' ' + variant : '')
  );
  row.append(...present);
  return row;
}
