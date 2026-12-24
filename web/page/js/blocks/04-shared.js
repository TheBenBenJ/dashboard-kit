function formatDay(dateText) {
  const isoDate = toIsoDate(dateText);
  return isNaN(new Date(isoDate)) ? '' : rkShortDate(isoDate, 'date');
}
function formatMoment(dateText) {
  const isoDate = toIsoDate(dateText);
  return isNaN(new Date(isoDate)) ? '' : rkShortDate(isoDate);
}
function hideEnclosingBlock(element, hide) {
  setTimeout(() => {
    const enclosingBlock = element.closest && element.closest('.bloc');
    if (enclosingBlock) enclosingBlock.style.display = hide ? 'none' : '';
  }, 0);
}
function toIsoDate(dateText) {
  return String(dateText || '').replace(/^(\d{4}-\d{2}-\d{2}) /, '$1T');
}
