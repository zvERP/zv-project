from odoo import _, api, fields, models


class ProjectProject(models.Model):
    _inherit = "project.project"

    # Since 17.0 a sale order is locked instead of reaching the removed 'done'
    # state, so the states to consider as confirmed budgets are the ones in
    # 'sale' only.
    _BUDGET_SALE_STATES = ("sale",)

    project_total_hours = fields.Float(
        string="Total Hours",
        compute="_compute_project_total_hours",
        compute_sudo=True,
        help="Sum of hours logged in timesheets for this project",
    )

    project_budget = fields.Monetary(
        string="Budget",
        compute="_compute_project_budget",
        compute_sudo=True,
        help="Untaxed amount of the sale order linked to this project",
    )

    @api.depends("timesheet_ids.unit_amount")
    def _compute_project_total_hours(self):
        data = self.env["account.analytic.line"]._read_group(
            [("project_id", "in", self.ids)],
            ["project_id"],
            ["unit_amount:sum"],
        )
        mapped = {project.id: unit_amount for project, unit_amount in data}
        for project in self:
            project.project_total_hours = mapped.get(project.id, 0.0)

    @api.depends("account_id")
    def _compute_project_budget(self):
        for project in self:
            budget_orders = project._get_project_budget_orders()
            project.project_budget = sum(budget_orders.mapped("amount_untaxed"))

    def _get_project_sale_orders(self):
        """Sale orders related to this project.

        ``sale.order.analytic_account_id`` was removed in 17.0: the analytic
        account is now carried by ``analytic_distribution`` on each sale order
        line, so the budgets are the sale orders whose lines are analysed (at
        least partially) on the project's analytic account. The sale orders the
        project and its tasks were generated from are always included.
        """
        self.ensure_one()
        orders = self.sale_order_id | self.task_ids.sale_order_id
        if self.account_id:
            sale_lines = self.env["sale.order.line"].search(
                [("analytic_distribution", "in", self.account_id.ids)]
            )
            orders |= sale_lines.order_id
        return orders

    def _get_project_budget_orders(self):
        self.ensure_one()
        return self._get_project_sale_orders().filtered(
            lambda so: so.state in self._BUDGET_SALE_STATES
        )

    def action_open_analytic_lines(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "analytic.account_analytic_line_action"
        )
        analytic_id = self.account_id.id
        action["name"] = "Gross Margin — %s" % self.name
        action["domain"] = [("account_id", "=", analytic_id)]
        action["context"] = {
            "search_default_group_date": 1,
            "default_account_id": analytic_id,
        }
        return action

    def action_view_confirmed_budgets(self):
        self.ensure_one()
        confirmed_orders = self._get_project_budget_orders()
        action = self.env["ir.actions.act_window"]._for_xml_id("sale.action_orders")
        action["name"] = _("%(name)s's Confirmed Budgets", name=self.name)
        action["domain"] = [
            ("id", "in", confirmed_orders.ids),
            ("state", "in", self._BUDGET_SALE_STATES),
        ]
        action["context"] = {"create": False}
        return action
