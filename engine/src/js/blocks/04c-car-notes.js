const CAR_ADD_SERVICE_FIELDS = [
  {
    name: 'date',
    label: 'Date',
    type: 'date',
    value: () => new Date().toISOString().slice(0, CAR_ISO_DATE_LENGTH),
  },
  { name: 'objet', label: 'Ce qui a été fait', type: 'text', value: '' },
  { name: 'garage', label: 'Garage', type: 'text', value: '' },
  { name: 'km', label: 'Kilométrage', type: 'number', value: '' },
  { name: 'montant', label: 'Montant (€)', type: 'number', value: '' },
];
const CAR_ADD_DUE_FIELDS = [
  { name: 'titre', label: 'Ce qui est à prévoir', type: 'text', value: '' },
  { name: 'date', label: 'Date', type: 'date', value: '' },
];
function carBuildNoteField({ name, label, type, value }) {
  const labelEl = el('label');
  const input = el('input');
  labelEl.appendChild(el('span', null, label));
  input.name = name;
  input.type = type;
  input.value = typeof value === 'function' ? value() : value;
  if (type === 'number') {
    input.min = '0';
    input.step = 'any';
  }
  labelEl.appendChild(input);
  return labelEl;
}
function carFillNoteSheet(body, close, { formId, key, fields }) {
  const form = el('form', 'vt-form');
  const note = el('p', 'note');
  form.id = formId;
  fields.forEach((field) => {
    form.appendChild(carBuildNoteField(field));
  });
  form.appendChild(note);
  form.onsubmit = (event) => {
    event.preventDefault();
    const values = Object.fromEntries(
      fields.map(({ name }) => [name, form.elements.namedItem(name).value])
    );
    rkPostJson({
      url: '/car/logbook',
      body: { [key]: values },
      statusEl: note,
      onSuccess: () => {
        close();
        carLoadState();
      },
    });
  };
  body.appendChild(form);
}
function carBuildSubmit(formId) {
  const submit = rkButton('Enregistrer', { primary: true, type: 'submit' });
  submit.setAttribute('form', formId);
  return submit;
}
function openCarAddServiceModal() {
  const formId = 'vt-carnet-ajout';
  rkOpenSheetModal({
    title: 'Ajouter une intervention',
    subtitle: 'Carnet d’entretien',
    footer: carBuildSubmit(formId),
    fill: (body, close) => {
      carFillNoteSheet(body, close, { formId, key: 'entretien', fields: CAR_ADD_SERVICE_FIELDS });
    },
  });
}
function openCarAddDueModal() {
  const formId = 'vt-echeance-ajout';
  rkOpenSheetModal({
    title: 'Ajouter une échéance',
    subtitle: 'À prévoir',
    footer: carBuildSubmit(formId),
    fill: (body, close) => {
      carFillNoteSheet(body, close, { formId, key: 'prevoir', fields: CAR_ADD_DUE_FIELDS });
    },
  });
}
