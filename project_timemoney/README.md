# Project hours and money

Adds hours and money indicators to projects:

- **Hours**: hours logged in the project's timesheets.
- **Gross Margin**: balance of the project's analytic account, with a button
  opening its analytic items.
- **Budget**: untaxed amount of the confirmed sale orders analysed on the
  project's analytic account, with a button opening them.

## Odoo 18.0 notes

- The analytic account of a project is `project.project.account_id`
  (`analytic_account_id` was renamed in 17.0).
- `analytic_account_balance` (`account_id.balance`) is provided by Odoo core
  since 17.0, so the module no longer defines it.
- `sale.order.analytic_account_id` was removed in 17.0 as well: the analytic
  account is now stored in `analytic_distribution` on each sale order line.
  The budget is therefore computed from the sale order lines distributed on
  the project's analytic account, plus the sale orders the project and its
  tasks were generated from.
- There is no `done` state for sale orders any more (they are locked instead),
  so only orders in state `sale` are counted as confirmed budgets.
