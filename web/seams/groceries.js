/* Courses: the card of the orders under the name of the shop, whichever it is. */

/** The shop beside the title, and how often the person goes. */
function kitOrdersHeader(frame, { derniere: last, prochaine: next }) {
  const header = frame.querySelector('.rk-cadre-t');
  const title = header?.querySelector('b');
  if (!title) return;
  title.append(el('small', null, last.magasin));
  header.append(rkStatusBadge(`Tous les ${next.rythme} j`));
}
