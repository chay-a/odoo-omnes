import logging

from odoo import http, _
from odoo.exceptions import UserError, ValidationError
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal

_logger = logging.getLogger(__name__)


class TrainingPortal(CustomerPortal):
    @http.route(['/my/training_hours', '/my/training_hours/page/<int:page>'], website=True, auth="user")
    def my_training_hours(self, selected_year="", page=0, error=None, **kwargs):
        domain = [('partner_id', '=', request.env.user.partner_id.id)]
        training_sessions = request.env['training_session'].search(domain)
        years = request.env['training_year'].search([('id', 'in', training_sessions.mapped('year_id').ids)], order='sequence asc')
        selected_year = int(selected_year) if str(selected_year).isdigit() else 0
        url_args = {}
        if selected_year:
            domain.append(('year_id', '=', selected_year))
            url_args['selected_year'] = selected_year
        training_sessions = training_sessions.search(domain)
        total_hours = self._get_total_hours(training_sessions.mapped('hours'))
        step = 12
        pager = request.website.pager(
            url='/my/training_hours',
            total=len(training_sessions),
            page=page,
            step=step,
            url_args=url_args,
        )
        offset = pager['offset']
        training_sessions = training_sessions[offset:offset + step]
        years_filter = [{"id": "0", "name": _("All Years")}]
        years_filter += [{"id": str(year.id), "name": year.name} for year in years]
        year_filter_props = {
            "selectedYear": str(selected_year) if selected_year else "",
            "years": years_filter,
            "default": "0",
        }
        values = {
            'training_sessions': training_sessions,
            'total_hours': total_hours,
            'pager': pager,
            'year_filter_props': year_filter_props,
            'training_techniques': request.env['training_technique'].search([]),
            'training_years': request.env['training_year'].search([]),
            'training_types': [("lifelong_learning", _("Lifelong Learning")), ("initial_learning", _("Initial Learning"))],
            'page': 'my_training_hours',
            'error': error,
        }
        return request.render("training_hours.portal_my_training", values)

    def _get_total_hours(self, training_hours):
        float_hours = sum(training_hours)
        hours, minutes = divmod(float_hours * 60, 60)
        time_str = "{:02d}h{:02d}".format(int(hours), int(minutes))
        return time_str

    @http.route(["/my/training/delete/<int:id>"], auth="user", website=True, type="json")
    def delete_training_session(self, id=0, **kwargs):
        training_session = request.env['training_session'].browse(id).exists()
        if training_session and training_session.partner_id == request.env.user.partner_id:
            training_session.sudo().delete_file()
            training_session.unlink()
        return {
            'redirect_url': "/my/training_hours",
        }

    @http.route("/my/training/new", auth="user", website=True, methods=['POST'])
    def new_training_session(self, **kwargs):
        missing_fields = [field for field in self._required_training_fields() if not kwargs.get(field)]
        if missing_fields:
            raise ValidationError(_("Missing required fields: %s", ", ".join(missing_fields)))
        file = kwargs['file']
        if not getattr(file, 'filename', None):
            raise ValidationError(_("The certificate is missing."))
        training_technique = self._browse_existing('training_technique', kwargs['training_technique_ids'])
        if not training_technique:
            raise ValidationError(_("Invalid technique id: %s", kwargs['training_technique_ids']))
        training_year = self._browse_existing('training_year', kwargs['year_id'])
        if not training_year:
            raise ValidationError(_("Invalid year id: %s", kwargs['year_id']))
        training_type = kwargs['type']
        if training_type not in dict(request.env['training_session']._fields['type'].selection):
            raise ValidationError(_("Invalid type: %s", training_type))
        try:
            hours = float(str(kwargs['hours']).replace(',', '.'))
        except ValueError:
            raise ValidationError(_("Invalid hours: %s", kwargs['hours']))
        # only the fields of the form: a member must not be able to set
        # nextcloud_file_url, share_file_source or another partner
        values = {
            'organisation': kwargs['organisation'],
            'type': training_type,
            'hours': hours,
            'training_technique_ids': training_technique.id,
            'year_id': training_year.id,
            'partner_id': request.env.user.partner_id.id,
        }
        try:
            with request.env.cr.savepoint():
                training_session = request.env['training_session'].sudo().create(values)
                training_session.upload_file(file, training_year.name)
        except UserError as e:
            _logger.error("Training session not created for %s: %s", request.env.user.partner_id, e)
            return request.redirect("/my/training_hours?error=upload")
        return request.redirect("/my/training_hours")

    def _browse_existing(self, model, record_id):
        if not str(record_id).isdigit():
            return request.env[model]
        return request.env[model].browse(int(record_id)).exists()

    def _required_training_fields(self):
        return ['organisation', 'type', 'hours', 'training_technique_ids', 'year_id', 'file']
