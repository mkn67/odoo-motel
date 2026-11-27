from email.utils import parseaddr

from odoo import _
from odoo.addons.auth_signup.controllers.main import AuthSignupHome
from odoo.exceptions import UserError
from odoo.http import request


class HomestaySignup(AuthSignupHome):
    def _prepare_signup_values(self, qcontext):
        values = super()._prepare_signup_values(qcontext)
        if not qcontext.get('token'):
            email = (values.get('login') or '').strip()
            phone = (request.params.get('phone') or '').strip()
            if parseaddr(email)[1] != email or '@' not in email or len(email) > 254:
                raise UserError(_('Vui lòng nhập địa chỉ email hợp lệ.'))
            if not phone or len(phone) > 30:
                raise UserError(_('Vui lòng nhập số điện thoại hợp lệ.'))
            values['login'] = email
            values['email'] = email
            values['phone'] = phone
        return values
