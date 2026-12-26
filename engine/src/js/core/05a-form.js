function rkFormField(label, control, help) {
  const field = el('label', 'rk-ch');
  field.append(el('span', 'rk-ch-l', label), control);
  if (help) field.appendChild(el('span', 'rk-ch-a', help));
  return field;
}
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
