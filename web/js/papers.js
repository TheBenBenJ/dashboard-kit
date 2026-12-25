/** The documents a person imports in a part: how they are sent, and the lines of those that are kept. */

import { change, connectionsOf } from './api.js';
import { el, notify, row, sentence } from './dom.js';
import { longDay, typeset } from './format.js';

const PHOTO_PX = 2000; // the longest side: enough to read a page, light enough to send
const PHOTO_QUALITY = 0.85;
const BASE64_CHUNK = 0x8000;
const PHOTO_UNREAD = 'cette photo ne s’ouvre pas ici : enregistre-la en JPEG';

/** The lists of records of a part: one, and one more for each other person followed. */
export const listsOf = (id) => connectionsOf(id).filter((item) => item.records);

/** The line of the document a record comes from; undefined when it was written by hand, or the document erased. */
export function sourceOf(id, ident) {
  const holder = listsOf(id).find((item) => item.papers.some((paper) => paper.id === ident));
  return (
    holder &&
    paperRow(
      holder,
      holder.papers.find((paper) => paper.id === ident),
    )
  );
}

const addressOf = (holder, paper) => `${window.KIT_BASE}/papers/${holder.id}/${paper.id}`;

/** A document kept; it opens in a page of its own. */
export function paperRow(holder, paper, trailing) {
  return row({
    picture: 'papiers',
    title: paper.name,
    texts: [`Importé le ${longDay(paper.day)}`, paper.about],
    trailing,
    onOpen: () => window.open(addressOf(holder, paper), '_blank', 'noopener'),
  });
}

export async function forget(id, paper) {
  const question = `Supprimer « ${paper.name} » ? Les fiches qu’il a données restent.`;
  if (!window.confirm(typeset(question))) return;
  await change('/api/records/change', { action: 'forget', capability: id, paper: paper.id })
    .then(() => notify('Supprimé.'))
    .catch((error) => notify(sentence(error.message)));
}

/** A photo at the size of a page to read, in the one format every AI knows. */
async function reducedPhoto(file) {
  const picture = await createImageBitmap(file).catch(() => {
    throw new Error(PHOTO_UNREAD);
  });
  const scale = Math.min(1, PHOTO_PX / Math.max(picture.width, picture.height));
  const canvas = el('canvas', {
    width: Math.round(picture.width * scale),
    height: Math.round(picture.height * scale),
  });
  canvas.getContext('2d').drawImage(picture, 0, 0, canvas.width, canvas.height);
  const made = await new Promise((done) => canvas.toBlob(done, 'image/jpeg', PHOTO_QUALITY));
  return { name: `${file.name.replace(/\.\w+$/, '')}.jpg`, bytes: await made.arrayBuffer() };
}

/** A document as the server takes it. */
export async function packed(file) {
  const isPhoto = file.type.startsWith('image/');
  const { name, bytes } = isPhoto
    ? await reducedPhoto(file)
    : { name: file.name, bytes: await file.arrayBuffer() };
  const all = new Uint8Array(bytes);
  let text = '';
  for (let at = 0; at < all.length; at += BASE64_CHUNK)
    text += String.fromCharCode(...all.subarray(at, at + BASE64_CHUNK));
  return { name, content: btoa(text) };
}
