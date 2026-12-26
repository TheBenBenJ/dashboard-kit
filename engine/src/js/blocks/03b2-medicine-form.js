const MEDICINE_UNITS = [
  'comprimé',
  'gélule',
  'sachet',
  'goutte',
  'dose',
  'bouffée',
  'ampoule',
  'injection',
  'patch',
  'application',
];
const MEDICINE_AS_NEEDED = '';
const MEDICINE_RHYTHMS = [
  { value: '1', label: 'par jour' },
  { value: '7', label: 'par semaine' },
  { value: '30', label: 'par mois' },
  { value: MEDICINE_AS_NEEDED, label: 'au besoin' },
];
const MEDICINE_COUNT_HELP = 'Compte ce qui reste après la prise d’aujourd’hui.';
const MEDICINE_STOP_HELP = 'Vide si tu le prends sans date de fin.';
const MEDICINE_LOOK_AGAIN_MS = [5000, 8000, 12000, 20000];
const MEDICINE_NEW = { amount: 1, period: 1, unit: MEDICINE_UNITS[0] };
function medicineInput(value, properties) {
  const input = el('input');
  const text = typeof value === 'number' ? String(value).replace('.', ',') : value || '';
  return Object.assign(input, { type: 'text', autocomplete: 'off', ...properties, value: text });
}
function medicineControls(known, left) {
  const units = [...new Set([known.unit, ...MEDICINE_UNITS])].filter(Boolean);
  const rhythm = known.amount ? String(known.period) : MEDICINE_AS_NEEDED;
  const quantity = { inputMode: 'decimal' };
  return {
    name: medicineInput(known.name, { required: true }),
    unit: rkFormSelect(
      units.map((unit) => ({ value: unit, label: unit })),
      known.unit
    ),
    period: rkFormSelect(MEDICINE_RHYTHMS, rhythm),
    amount: medicineInput(known.amount, quantity),
    left: medicineInput(left, quantity),
    box: medicineInput(known.box, quantity),
    usage: medicineInput(known.usage, { placeholder: 'Le matin, avec un verre d’eau' }),
    prescriber: medicineInput(known.prescriber, { placeholder: 'Dr Martin' }),
    until: medicineInput(known.until, { type: 'date' }),
    stops: medicineInput(known.stops, { type: 'date' }),
  };
}
function medicineFields(controls) {
  const amount = rkFormField('Tu en prends', controls.amount);
  const follow = () => {
    amount.hidden = controls.period.value === MEDICINE_AS_NEEDED;
  };
  controls.period.addEventListener('change', follow);
  follow();
  return [
    rkFormField('Nom du médicament', controls.name),
    rkFormField('Forme', controls.unit),
    rkFormField('Rythme', controls.period),
    amount,
    rkFormField('Il t’en reste (facultatif)', controls.left, MEDICINE_COUNT_HELP),
    rkFormField('Une boîte en contient (facultatif)', controls.box),
    rkFormField('Comment le prendre (facultatif)', controls.usage),
    rkFormField('Médecin (facultatif)', controls.prescriber),
    rkFormField('Ordonnance valable jusqu’au (facultatif)', controls.until),
    rkFormField('Fin du traitement (facultatif)', controls.stops, MEDICINE_STOP_HELP),
  ];
}
function medicineWritten(controls) {
  const entries = Object.entries(controls).map(([key, control]) => [key, control.value]);
  return { ...Object.fromEntries(entries), period: Number(controls.period.value) || null };
}
function medicineSaved() {
  document.getElementById('rk-lecteur')?.__close?.();
  window.RK_AWAIT_UPDATE = Date.now();
  for (const delay of MEDICINE_LOOK_AGAIN_MS) setTimeout(() => window.rkProbe?.(), delay);
}
function openMedicineForm(med, lists = []) {
  const controls = medicineControls(med ? med.saisie : MEDICINE_NEW, med?.reste);
  const choices = lists.map((list) => ({ value: list.id, label: list.nom }));
  const list = choices.length > 1 ? rkFormSelect(choices, choices[0].value) : null;
  const statusEl = el('span', 'st');
  const form = el('form', 'rk-form');
  const send = (change) =>
    rkPostJson({
      url: '/treatments',
      body: { liste: change },
      statusEl,
      onSuccess: medicineSaved,
    });
  form.id = 'rk-trt-form';
  form.append(...medicineFields(controls));
  if (list) form.appendChild(rkFormField('Dans la liste', list));
  form.appendChild(statusEl);
  form.onsubmit = (event) => {
    event.preventDefault();
    send({
      action: 'save',
      id: med?.id,
      list: list?.value || lists[0]?.id,
      medicine: medicineWritten(controls),
    });
  };
  const footer = document.createDocumentFragment();
  if (med) footer.appendChild(rkRemoveButton(() => send({ action: 'remove', id: med.id })));
  const save = rkButton('Enregistrer', { primary: true, type: 'submit' });
  save.setAttribute('form', form.id);
  footer.appendChild(save);
  rkOpenSheetModal({
    title: med ? med.nom : 'Ajouter un médicament',
    subtitle: 'Traitement',
    fill: (area) => area.appendChild(form),
    footer,
  });
}
function medicineAddRow(block) {
  const row = el('div', 'rk-form-add');
  row.appendChild(
    rkButton('Ajouter un médicament', {
      primary: !block.meds?.length,
      onClick: () => openMedicineForm(null, block.listes),
    })
  );
  return row;
}
