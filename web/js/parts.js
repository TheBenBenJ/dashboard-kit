/** The parts made of records (« fiches »): written by hand, or read by an AI in the documents the person imports. */

import { capability, change, connectionsOf, post, reload, store } from './api.js';
import { actionButton, actions, button, el, folded, heading, list, notify, row } from './dom.js';
import { field, fieldsView, guideView, startingValues } from './form.js';
import { longDay, money, plural, typeset } from './format.js';
import { lookOf, sheetPicture } from './looks.js';
import { forget, listsOf, packed, paperRow } from './papers.js';
import { editMedicine } from './treatment.js';
import { ui } from './ui.js';

const ABOUT_ROWS = 3;
const ACCEPT = '.pdf,.txt,.md,.csv,.tsv,.docx,.xlsx,.odt,.ods,.html,.eml,image/*';
const WHO = 'who'; // the setting of a list that says whom it is for
const NO_AI =
  'Branche une IA dans Services pour lire tes documents. Sans elle, écris tes fiches à la main.';

/** What declares the kinds of records of a part; undefined for a part that only services feed. */
export const recordsOf = (id) =>
  store.state.providers.find((item) => item.capability === id && item.records.length);

const kindOf = (id, name) => recordsOf(id).records.find((kind) => kind.id === name);

/** A record by the name the page gives it (`<list>.<record>`), with the part and the list it belongs to. */
function found(ident) {
  const [owner, name] = ident.split('.');
  const holder = store.state.connections.find((item) => item.id === owner);
  const record = holder?.records?.find((item) => item.id === name);
  return record && { holder, record, kind: kindOf(holder.capability, record.kind) };
}

/** The value of a field as it is read. */
function shown(item, value) {
  if (item.type === 'money') return money(value);
  if (item.type === 'day') return longDay(value);
  if (item.type === 'select')
    return item.options.find((one) => one.value === value)?.label ?? value;
  const unit = item.type === 'percent' ? '%' : item.unit;
  const text = typeof value === 'number' ? value.toLocaleString('fr-FR') : value;
  return unit ? `${text}\u00a0${unit}` : text;
}

/** What a form shows of a kind: some fields are only asked of the AI. */
const formOf = (kind) => ({ ...kind, fields: kind.fields.filter((item) => !item.asked) });

const known = (kind, values) => kind.fields.filter((item) => values[item.key] !== undefined);
const factsOf = (kind, values) =>
  known(kind, values).map((item) => ({ label: item.label, value: shown(item, values[item.key]) }));

/** The figure of a record, then its notes: what its line says under its name. */
function summaryOf(kind, values) {
  const keys = [kind.figure, ...kind.notes].filter((key) => values[key] !== undefined);
  const facts = keys.map((key) =>
    shown(
      kind.fields.find((item) => item.key === key),
      values[key],
    ),
  );
  return [kind.name, ...facts].join(', ');
}

function openSheet(id, title, fill, subtitle = capability(id).label) {
  ui().rkOpenSheetModal({
    title: typeset(title),
    subtitle,
    picture: sheetPicture(id),
    halo: lookOf(id).halo,
    fill: (area, close) => {
      const content = el('div', { class: 'kit-stack' });
      area.append(content);
      fill(content, close);
    },
  });
}

const written = (value) => (typeof value === 'number' ? String(value).replace('.', ',') : value);

/** What the form of a record starts with: a number is written with the comma of a French keyboard. */
const startingFrom = (kind, values) =>
  Object.fromEntries(
    formOf(kind).fields.map((item) => [item.key, written(values[item.key]) ?? '']),
  );

/** The fields of a record; `values` changes as they are typed. */
function recordFields(kind, values) {
  const area = el('div');
  const draw = (focused) => {
    area.replaceChildren(fieldsView(formOf(kind), { values, redraw: draw }));
    if (focused) document.getElementById(focused)?.focus();
  };
  draw();
  return area;
}

/** The form of a record: a new one of a kind, or one already there. */
function fillForm(area, close, { id, kind, record, holder }) {
  const values = startingFrom(kind, record?.values ?? {});
  const save = actionButton(
    'Enregistrer',
    async () => {
      await change('/api/records/change', {
        action: 'save',
        capability: id,
        list: holder?.id,
        id: record?.id,
        kind: kind.id,
        values,
      });
      close();
      notify(record ? 'Enregistré.' : 'Fiche ajoutée.');
    },
    { kind: 'main', busy: 'Enregistrement…' },
  );
  const remove = record && removal(id, kind, record, close);
  area.replaceChildren(
    ...[recordFields(kind, values), actions(save.control, remove?.control), save.message].filter(
      Boolean,
    ),
  );
}

function removal(id, kind, record, close) {
  return actionButton('Supprimer', async () => {
    const name = record.values[kind.title];
    if (!window.confirm(typeset(`Supprimer « ${name} » ?`))) return;
    await change('/api/records/change', { action: 'remove', capability: id, id: record.id });
    close();
    notify('Supprimé.');
  });
}

/** Writes a record by hand: first its kind, when the part has several. */
export function writeRecord(id, wanted) {
  const { records: kinds } = recordsOf(id);
  const only = wanted ? kindOf(id, wanted) : kinds.length === 1 && kinds[0];
  openSheet(id, 'Écrire une fiche', (area, close) => {
    const [holder] = listsOf(id);
    const fill = (kind) => fillForm(area, close, { id, kind, holder });
    if (only) fill(only);
    else
      area.append(list(kinds.map((kind) => row({ title: kind.name, onOpen: () => fill(kind) }))));
  });
}

/** What a record says, the document it comes from, and the way to change it. */
export function openRecord(ident) {
  const place = found(ident);
  if (!place) return;
  const { holder, record, kind } = place;
  const id = holder.capability;
  openSheet(id, String(record.values[kind.title]), (area, close) => {
    const paper = holder.papers.find((item) => item.id === record.paper);
    const facts = el('div');
    ui().rkSheetRows(facts, factsOf(kind, record.values).slice(1));
    area.append(
      facts,
      ...(paper ? [list([paperRow(holder, paper)])] : []),
      actions(
        button('Modifier', () => fillForm(area, close, { id, kind, record, holder }), {
          kind: 'main',
        }),
      ),
    );
  });
}

/** Imports documents: what they are, which AI reads them, then the records found, to accept or correct. */
class ImportForm {
  constructor(id, close) {
    this.id = id;
    this.close = close;
    this.files = [];
    this.about = '';
    this.found = []; // one line per document: `{ paper, records }`
    const ais = connectionsOf('ai').filter((item) => !item.muted);
    const { writer } = store.state.preferences;
    this.ais = ais;
    this.ai = (ais.find((item) => item.id === writer) ?? ais[0])?.id;
    this.list = listsOf(id)[0]?.id;
    this.node = el('div', { class: 'kit-stack' });
    this.ask();
  }

  ask() {
    if (!this.ais.length) {
      const { record, write } = waysOf(this.id);
      const byHand = button(record, () => this.leaveTo(() => write(this.id)));
      this.node.replaceChildren(el('p', { class: 'note' }, NO_AI), actions(byHand));
      return;
    }
    const papers = el('input', {
      id: 'import-papers',
      type: 'file',
      multiple: true,
      accept: ACCEPT,
    });
    papers.addEventListener('change', () => {
      this.files = [...papers.files];
    });
    const about = el('textarea', {
      id: 'import-about',
      rows: ABOUT_ROWS,
      value: this.about,
      oninput: (event) => {
        this.about = event.target.value;
      },
    });
    const read = actionButton('Lire', () => this.read(), { kind: 'main', busy: 'Lecture…' });
    this.node.replaceChildren(
      el(
        'div',
        { class: 'kit-fields' },
        field(papers.id, 'Documents', papers, {
          isOptional: true,
          help: 'PDF, photo, tableur, texte ou mail.',
        }),
        field(about.id, 'Ce qu’il faut savoir', about, {
          isOptional: true,
          help: 'Dis ce que c’est, ou ce que le document ne dit pas. Tu peux aussi tout écrire ici, sans document.',
        }),
        ...(listsOf(this.id).length > 1 ? [this.listField()] : []),
        this.aiField(),
      ),
      actions(read.control),
      read.message,
    );
  }

  /** Whose list the records go to, when several people are followed. */
  listField() {
    const lists = listsOf(this.id).map(({ id, name }) => el('option', { value: id }, name));
    const choice = el('select', { id: 'import-list' }, lists);
    choice.value = this.list;
    choice.addEventListener('change', () => {
      this.list = choice.value;
    });
    return field(choice.id, 'Dans la liste', choice);
  }

  aiField() {
    const label = ({ id, name, sees }) =>
      el('option', { value: id }, sees.length ? `${name} (texte et photos)` : name);
    const choice = el('select', { id: 'import-ai' }, this.ais.map(label));
    choice.value = this.ai;
    choice.addEventListener('change', () => {
      this.ai = choice.value;
    });
    return field(choice.id, 'Lu par', choice, {
      help: 'Le document n’est envoyé qu’à cette IA. Rien n’est enregistré avant ton accord.',
    });
  }

  /** One question per document: a small model reads them better, and each record keeps its own. */
  async read() {
    const { id, about, ai, list } = this;
    const papers = this.files.length ? await Promise.all(this.files.map(packed)) : [null];
    this.found = [];
    for (const paper of papers) {
      const { records } = await post('/api/records/read', {
        capability: id,
        list,
        about,
        ai,
        paper,
      });
      const kept = records.map((record) => ({ ...record, isKept: true }));
      this.found.push({ paper, records: kept });
    }
    if (!this.found.some(({ records }) => records.length))
      return 'Rien trouvé pour cette rubrique. Dis ce que c’est, ou écris la fiche à la main.';
    this.review();
    return '';
  }

  /** What was read, before anything is written. */
  review() {
    const lines = this.found.flatMap(({ records }) => records.map((record) => this.line(record)));
    const add = actionButton('Ajouter', () => this.accept(), {
      kind: 'main',
      busy: 'Enregistrement…',
    });
    this.node.replaceChildren(
      heading(`${plural(lines.length, 'fiche trouvée', 'fiches trouvées')}, à vérifier`),
      list(lines),
      actions(
        add.control,
        button('Recommencer', () => this.ask()),
      ),
      add.message,
    );
  }

  line(record) {
    const kind = kindOf(this.id, record.kind);
    const gaps = kind.fields.filter(
      (item) => item.required && record.values[item.key] === undefined,
    );
    const names = (fields) => fields.map((item) => item.label.toLowerCase()).join(', ');
    const toggle = ui().rkMiniSwitch({ on: record.isKept, label: 'Garder cette fiche' });
    toggle.addEventListener('click', () => {
      record.isKept = toggle.getAttribute('aria-checked') !== 'true';
      toggle.setOn(record.isKept);
    });
    return row({
      title: String(record.values[kind.title]),
      texts: [
        summaryOf(kind, record.values),
        record.says && `Lu : « ${record.says} »`,
        record.same && 'Corrige la fiche du même nom',
      ],
      failure: [
        gaps.length > 0 && !record.same && `Il manque : ${names(gaps)}`,
        record.lost.length > 0 && `Pas lu : ${record.lost.join(', ').toLowerCase()}`,
      ]
        .filter(Boolean)
        .join('. '),
      trailing: el('span', { class: 'kit-inline' }, [
        button('Corriger', () => this.correct(kind, record)),
        toggle,
      ]),
    });
  }

  correct(kind, record) {
    const values = startingFrom(kind, record.values);
    const done = () => {
      const typed = Object.entries(values).filter(([, value]) => value !== '');
      Object.assign(record, { values: Object.fromEntries(typed), lost: [], isKept: true });
      this.review();
    };
    this.node.replaceChildren(
      recordFields(kind, values),
      actions(
        button('Valider', done, { kind: 'main' }),
        button('Retour', () => this.review()),
      ),
    );
  }

  async accept() {
    const { id, about, list } = this;
    const wanted = this.found.map(({ paper, records }) => ({
      paper,
      records: records.filter((record) => record.isKept),
    }));
    const kept = wanted.filter(({ records }) => records.length);
    if (!kept.length) return 'Garde au moins une fiche.';
    for (const { paper, records } of kept) {
      const facts = records.map(({ kind, values, same }) => ({ kind, values, id: same }));
      await change('/api/records/accept', { capability: id, list, about, paper, records: facts });
    }
    const count = kept.reduce((sum, { records }) => sum + records.length, 0);
    this.close();
    notify(`${plural(count, 'fiche ajoutée', 'fiches ajoutées')}.`);
    return '';
  }

  leaveTo(next) {
    this.close();
    next();
  }
}

export async function importPapers(id) {
  await reload().catch((error) => notify(error.message));
  openSheet(id, waysOf(id).paper, (area, close) => area.append(new ImportForm(id, close).node));
}

const USUAL_WAYS = {
  paper: 'Importer un document',
  record: 'Écrire une fiche',
  papers: 'Tes documents',
  write: writeRecord,
};
/** The parts that say it in words of their own, or that have a form of their own. */
const OWN_WAYS = {
  treatment: {
    paper: 'Importer une ordonnance',
    record: 'Ajouter un médicament',
    papers: 'Tes ordonnances',
    write: () => editMedicine(),
  },
};
const waysOf = (id) => ({ ...USUAL_WAYS, ...OWN_WAYS[id] });

/** The two ways to fill a part, the import first. */
export function waysToFill(id, { isFirst = false } = {}) {
  const { paper, record, write } = waysOf(id);
  return [
    button(paper, () => importPapers(id), { kind: isFirst ? 'main' : 'plain' }),
    button(record, () => write(id)),
  ];
}

const recordsKept = (id) =>
  listsOf(id).flatMap((holder) => holder.records.map((record) => ({ holder, record })));

/** « 7 fiches », or that the part waits for its first one. */
export function holds(id) {
  const count = recordsKept(id).length;
  return count ? plural(count, 'fiche', 'fiches') : 'À remplir';
}

function recordRow({ holder, record }) {
  const kind = kindOf(holder.capability, record.kind);
  return row({
    title: String(record.values[kind.title]),
    texts: [summaryOf(kind, record.values)],
    onOpen: () => openRecord(`${holder.id}.${record.id}`),
  });
}

/** The few settings a part has, besides its records. */
function settingsForm(chosen, holder) {
  if (!chosen.fields.length) return [];
  const values = startingValues(chosen, holder);
  const area = el('div');
  const draw = (focused) => {
    area.replaceChildren(fieldsView(chosen, { values, connection: holder, redraw: draw }));
    if (focused) document.getElementById(focused)?.focus();
  };
  draw();
  const save = actionButton('Enregistrer', async () => {
    const { id, name } = holder;
    await change('/api/connections/save', { provider: chosen.id, id, name, settings: values });
    return 'Enregistré.';
  });
  return [heading('Réglages'), area, actions(save.control), save.message];
}

function erasure(id, holder, close) {
  const erase = actionButton('Tout effacer', async () => {
    const question = `Effacer « ${capability(id).label} », ses fiches et ses documents ?`;
    if (!window.confirm(typeset(question))) return;
    await change('/api/connections/delete', { id: holder.id });
    close();
    notify('Effacé.');
  });
  return [actions(erase.control), erase.message];
}

/** What is set and erased list by list; each one under its name when several people are followed. */
function listForms(id, chosen, close) {
  const lists = listsOf(id);
  const formsOf = (holder) => [...settingsForm(chosen, holder), ...erasure(id, holder, close)];
  return lists.length > 1
    ? lists.map((holder) => folded(holder.name, formsOf(holder)))
    : formsOf(lists[0]);
}

/** One more list for somebody else, in the parts where a list says whom it is for. */
function followForm(chosen) {
  if (!chosen.fields.some((item) => item.key === WHO)) return [];
  const who = el('input', { id: 'follow-who', autocomplete: 'off' });
  const add = actionButton('Ajouter', async () => {
    const name = who.value.trim();
    if (!name) return 'Écris son prénom.';
    await change('/api/connections/save', { provider: chosen.id, name, settings: { [WHO]: name } });
    who.value = '';
    return 'Ajouté. Choisis sa liste quand tu importes ou écris.';
  });
  const form = [field(who.id, 'Son prénom', who), actions(add.control), add.message];
  return [folded('Suivre une autre personne', form)];
}

/** A part in its own sheet: what it holds, the ways to add to it, its settings; or how it is filled. */
export function openPart(id) {
  const chosen = recordsOf(id);
  const [holder] = listsOf(id);
  const fill = (area, close) => {
    if (holder)
      area.append(
        list(recordsKept(id).map(recordRow)),
        actions(...waysToFill(id)),
        folded('Contexte', aboutForm(id)),
        ...followForm(chosen),
        ...listForms(id, chosen, close),
      );
    else area.append(guideView(chosen, {}), actions(...waysToFill(id, { isFirst: true })));
  };
  openSheet(id, capability(id).label, fill, holder ? holds(id) : chosen.summary);
}

/** What the person says of a part in their words: the routines and the AI that reads its documents know it. */
function aboutForm(id) {
  const [holder] = listsOf(id);
  const text = el('textarea', { id: `about-${id}`, rows: ABOUT_ROWS, value: holder?.about ?? '' });
  const save = actionButton('Enregistrer', async () => {
    const said = { action: 'about', capability: id, list: holder?.id, about: text.value };
    await change('/api/records/change', said);
    return 'Enregistré.';
  });
  return [
    field(text.id, 'Ce qu’une IA doit savoir', text, {
      isOptional: true,
      help: 'Ta situation, tes habitudes : relu à chaque import, et par les routines à qui tu donnes cette rubrique.',
    }),
    actions(save.control),
    save.message,
  ];
}

/** The last card of such a part: its documents, and the way to add to it. */
export function papersCard({ besoin: id }) {
  const papers = listsOf(id).flatMap((holder) =>
    holder.papers.toReversed().map((paper) =>
      paperRow(
        holder,
        paper,
        button('Supprimer', () => forget(id, paper)),
      ),
    ),
  );
  return ui().rkCard({
    title: waysOf(id).papers,
    halo: lookOf(id).halo,
    mark: 'papiers',
    content: el(
      'div',
      { class: 'kit-stack' },
      papers.length > 0 && list(papers),
      actions(
        ...waysToFill(id),
        button('Voir les fiches', () => openPart(id)),
      ),
      folded('Contexte', aboutForm(id)),
    ),
  });
}
