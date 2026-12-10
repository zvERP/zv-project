from odoo import Command
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestProjectTimeMoney(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project = cls.env["project.project"].create(
            {
                "name": "Time & Money",
                "allow_billable": True,
                "allow_timesheets": True,
            }
        )
        cls.env["hr.employee"].create(
            {
                "name": "Time & Money Employee",
                "user_id": cls.env.uid,
                "company_id": cls.env.company.id,
            }
        )
        cls.partner = cls.env["res.partner"].create({"name": "Budget Customer"})
        cls.product = cls.env["product.product"].create(
            {
                "name": "Billable Service",
                "type": "service",
                "invoice_policy": "order",
                "list_price": 100.0,
            }
        )

    def _create_order(self, **vals):
        order_vals = {
            "partner_id": self.partner.id,
            "order_line": [
                Command.create({"product_id": self.product.id, "product_uom_qty": 2.0})
            ],
        }
        order_vals.update(vals)
        return self.env["sale.order"].create(order_vals)

    def _distribution_account_ids(self, order):
        return {
            int(account_id)
            for key in order.order_line.analytic_distribution or {}
            for account_id in key.split(",")
        }

    def test_project_total_hours(self):
        """The logged hours of the project are summed."""
        self.env["account.analytic.line"].create(
            [
                {"name": "Design", "project_id": self.project.id, "unit_amount": 2.5},
                {"name": "Review", "project_id": self.project.id, "unit_amount": 1.25},
            ]
        )
        self.project.invalidate_recordset(["project_total_hours"])
        self.assertAlmostEqual(self.project.project_total_hours, 3.75)

    def test_project_total_hours_without_timesheets(self):
        self.assertEqual(self.project.project_total_hours, 0.0)

    def test_project_budget_from_confirmed_order(self):
        """A confirmed sale order analysed on the project account is budgeted."""
        order = self._create_order(project_id=self.project.id)
        self.assertIn(
            self.project.account_id.id,
            self._distribution_account_ids(order),
            "The sale order line is analysed on the project's analytic account",
        )

        self.project.invalidate_recordset(["project_budget"])
        self.assertEqual(
            self.project.project_budget, 0.0, "Draft orders are not budgeted"
        )

        order.action_confirm()
        self.project.invalidate_recordset(["project_budget"])
        self.assertAlmostEqual(self.project.project_budget, order.amount_untaxed)

    def test_project_budget_excludes_unconfirmed_orders(self):
        """Only confirmed (state 'sale') orders make up the budget."""
        draft_order = self._create_order(project_id=self.project.id)
        cancelled_order = self._create_order(project_id=self.project.id)
        cancelled_order.action_cancel()
        confirmed_order = self._create_order(project_id=self.project.id)
        confirmed_order.action_confirm()

        self.project.invalidate_recordset(["project_budget"])
        self.assertAlmostEqual(
            self.project.project_budget, confirmed_order.amount_untaxed
        )
        self.assertEqual(self.project._get_project_budget_orders(), confirmed_order)
        self.assertNotIn(draft_order, self.project._get_project_budget_orders())

    def test_project_budget_follows_analytic_distribution(self):
        """The analytic distribution of the lines links the order to the project."""
        order = self._create_order()
        self.assertFalse(order.project_id)
        order.order_line.analytic_distribution = {
            str(self.project.account_id.id): 100,
        }
        order.action_confirm()

        self.project.invalidate_recordset(["project_budget"])
        self.assertAlmostEqual(self.project.project_budget, order.amount_untaxed)

    def test_action_open_analytic_lines(self):
        action = self.project.action_open_analytic_lines()
        self.assertEqual(action["res_model"], "account.analytic.line")
        self.assertEqual(
            action["domain"], [("account_id", "=", self.project.account_id.id)]
        )
        self.assertEqual(
            action["context"]["default_account_id"], self.project.account_id.id
        )
        self.assertIn(self.project.name, action["name"])

    def test_action_view_confirmed_budgets(self):
        order = self._create_order(project_id=self.project.id)
        order.action_confirm()

        action = self.project.action_view_confirmed_budgets()
        self.assertEqual(action["res_model"], "sale.order")
        self.assertEqual(action["domain"][0], ("id", "in", order.ids))
        self.assertEqual(action["domain"][1], ("state", "in", ("sale",)))
        self.assertFalse(action["context"]["create"])
