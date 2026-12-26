/* What the forms of the sheets share: a labelled control, a dropdown, a removal that is confirmed. */

/**
 * A labelled control of the form.
 * @param {string} label
 * @param {HTMLElement} control
 * @param {string} [help] sentence under the control
 * @returns {HTMLLabelElement}
 */
function rkFormField(label, control, help) {
  const field = el('label', 'rk-ch');
  field.append(el('span', 'rk-ch-l', label), control);
  if (help) field.appendChild(el('span', 'rk-ch-a', help));
  return field;
}

/**
 * A dropdown.
 * @param {Array<{value: string, label: string}>} choices
 * @param {string} value
 * @returns {HTMLSelectElement}
 */
function rkFormSelect(choices, value) {
  const select = el('select');
  for (const choice of choices) {
    const option = el('option', null, choice.label);
    option.value = choice.value;
    select.appendChild(option);
  }
  select.value = value;
  return select;
}

/**
 * « Supprimer », which asks a second touch: what is removed is gone for good.
 * @param {function(): void} onRemove
 * @returns {HTMLElement}
 */
function rkRemoveButton(onRemove) {
  let isSure = false;
  const button = rkButton('Supprimer', {
    onClick: () => {
      if (isSure) return onRemove();
      isSure = true;
      button.textContent = 'Supprimer pour de bon';
    },
  });
  return button;
}
