/*
 * What the person writes about the car: a service done, a due date. One form for both, sent to
 * POST /car/logbook. Exports: openCarAddServiceModal and openCarAddDueModal, used by
 * 04a-car-overview.js. Depends on 04-car.js (carLoadState) and core/02-components.js.
 */
const CAR_ADD_SERVICE_FIELDS = [
  /* computed when the sheet opens, not when the script loads: the page stays open for days */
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

/**
 * One labelled field of the form.
 * @param {{ name: string, label: string, type: string, value: string|(() => string) }} field
 * @returns {HTMLLabelElement}
 */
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

/**
 * Fills the sheet with the form and sends it to the logbook (the submit button is in the footer).
 * @param {HTMLElement} body - the sheet body
 * @param {() => void} close - closes the sheet
 * @param {{ formId: string, key: string, fields: Array<object> }} options - `key`: the change of
 *   POST /car/logbook, which takes the fields by name
 * @returns {void}
 */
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

/**
 * The footer button that sends the form of a sheet.
 * @param {string} formId
 * @returns {HTMLButtonElement}
 */
function carBuildSubmit(formId) {
  const submit = rkButton('Enregistrer', { primary: true, type: 'submit' });
  submit.setAttribute('form', formId);
  return submit;
}

/**
 * Opens the form that adds a service to the logbook.
 * @returns {void}
 */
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

/**
 * Opens the form that adds a due date.
 * @returns {void}
 */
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
