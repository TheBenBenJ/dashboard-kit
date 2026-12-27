/* The treatment screen: the card of the program, with the texts of `kit/page/treatment.py` and the sheets of the kit. */

/** What is left, as the server says it. */
function pacingMedCell(med) {
  return {
    libelle: med.court,
    valeur: med.valeur,
    note: med.note,
    ico: 'rk-pilule',
    teinte: med.teinte,
  };
}

function pacingMedSheet(med) {
  KIT.openMedicine(med);
}

function pacingPrescriptionRows(prescription) {
  return prescription.lignes;
}

/** The frame of the card already has its title. */
function pacingHeader() {}

/** The one-off reminders of the kit are its tasks. */
function pacingReminderCheckbox() {
  return null;
}

/** The form of the program: the kit has its own (`web/js/treatment.js`). */
function medicineAddRow() {}
