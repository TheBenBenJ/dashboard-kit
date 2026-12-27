/* Budget: what the kit says of a movement, and which categories count before any budget is set. */

const bankTxOrigin = () => 'Mouvement de ton compte';

/** Nothing is left to do in another application: a movement is filed here. */
const bankTxTodo = () => [];

/** Every category counts as long as none has a budget. */
const budgetIsCounted = (category, _index, all) =>
  category.budget_mois != null || all.every((other) => other.budget_mois == null);
