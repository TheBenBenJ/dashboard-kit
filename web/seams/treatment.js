/* The treatment screen: the card of the exported page, with the texts of `kit/page/treatment.py` and the sheets of the kit. */

/** What is left, as the server says it. */
function medicineCell(med) {
  return {
    libelle: med.court,
    valeur: med.valeur,
    note: med.note,
    ico: 'rk-pilule',
    teinte: med.teinte,
  };
}

function medicineSheet(med) {
  KIT.openMedicine(med);
}

function prescriptionRows(prescription) {
  return prescription.lignes;
}

/** The frame of the card already has its title. */
function panelHeader() {}

/** The one-off reminders of the kit are its tasks. */
function treatmentReminderCheckbox() {
  return null;
}

/** The form of the exported page: the kit has its own (`web/js/treatment.js`). */
function medicineAddRow() {}
