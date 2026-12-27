from odoo import fields, models


class HomestayWebsiteTransferVerification(models.TransientModel):
    _name = 'homestay.website.transfer.verify'
    _description = 'Xác minh chuyển khoản Website'

    booking_id = fields.Many2one('homestay.booking', required=True, readonly=True)
    company_id = fields.Many2one(related='booking_id.company_id')
    statement_line_id = fields.Many2one('account.bank.statement.line', required=True)

    def action_confirm(self):
        self.ensure_one()
        self.booking_id._website_verify_transfer(self.statement_line_id)
        return {'type': 'ir.actions.act_window_close'}
