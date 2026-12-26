# health_refunds

Follows the refunds of care (CPAM, mutual insurance) against the care the owner paid, and lets them tick a care
themselves. Bankin' notifies every credit, as it does for every debit.

## Inputs
- `data/stores/banque-historique.json`: the Bankin' movements accumulated by `collectors/gmail.py` (debits and credits).
- `data/stores/remboursements-pointage.json`: the hand marks `{movement id: "attente" | "rembourse" | "sans"}`
  (no entry = automatic).
- `POST /expense-refund` `{id, pointage}` from the expense sheet (`src/js/blocks/01i-budget-refunds.js`).

## Steps
1. `assign_budget_category` (`build/budget/bank.py`) classifies a credit of a health payer (CPAM, Assurance Maladie,
   Ameli, Alan, mutuelle) up to 150 € as `remboursement` of « Santé et bien-être », before the income exclusion;
   above 150 € (daily sickness allowance) it stays an income.
2. The tracking counts a refund as negative spending of the envelope; the month's savings lower the spending instead
   of adding income (`build/budget/tracking/month.py`).
3. `match_refunds` (`build/budget/refunds.py`, pure) follows the cares of a refundable category (doctor, pharmacy,
   dentist…) or with a hand mark, and gives each refund, oldest first, to the oldest open cares paid on or before
   its day. A mark `rembourse` or `sans` closes a care; `attente` follows a care its category does not name.
4. `build/budget/tracking/refunds.py` reads the marks, puts the state on every operation of the envelope (`remb`) and
   lays out the table and the reading point.
5. The route validates the id (known movement) and the mark, then writes the store and schedules a rebuild.

## Outputs
- `remb` `{etat, texte, recu, pointage, retard?}` on the `BudgetOperation` of the health envelope (`RefundStatus`,
  `core/budget_models.py`), read by the expense sheet.
- The table block « Remboursements santé » (`TableBlock` with `ops` and `soins`, drawn as a
  list by `renderBudgetRefundsList`, Budget part `suivi`) and the analysis point
  « Remboursements santé. » (alert when a care waits for more than 30 days).
- `data/stores/remboursements-pointage.json`, written through `core/json_store.py`.

## Failures
- Damaged marks store: a `budget` incident in `data/logs/incidents.json`, the matching runs without marks.
- Missing bank history: no tracking, no table; the route answers 500 like the other expense routes.
- A wrong id or mark: 400 with the reason; the sheet says « Pas enregistré, réessaie ».

## Tests
- `tests/test_budget_refunds.py`, `tests/test_budget_tracking_refunds.py`, `tests/test_api_write_routes.py`.
