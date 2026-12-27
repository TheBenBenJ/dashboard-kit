/* Courses: the card of the orders under the name of the shop, whichever it is. */

/** The shop beside the title, and how often the person goes. */
function kitOrdersHeader(frame, { derniere: last, prochaine: next }) {
  const header = frame.querySelector('.rk-cadre-t');
  const title = header?.querySelector('b');
  if (!title) return;
  title.append(el('small', null, last.magasin));
  header.append(rkStatusBadge(`Tous les ${next.rythme} j`));
}

/** An order is not always one to pick up, and its shop is named. */
const DRIVE_WORDS = {
  done: 'Commande du ',
  planned: 'Prévue le ',
  date: 'Date',
  day: 'Faite',
};
const driveSource = (last) => last?.magasin || 'Courses';
