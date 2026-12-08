import logging

from odoo import fields, http, _
from odoo.exceptions import ValidationError
from odoo.http import request, route

from odoo.addons.portal.controllers.portal import CustomerPortal

_logger = logging.getLogger(__name__)


class VolunteeringPortal(CustomerPortal):
    @http.route(["/my/volunteering", "/my/volunteering/page/<int:page>"], auth="user", website=True)
    def volunteering(self, selected_year='', page=0, **kwargs):
        partner = request.env.user.partner_id
        domain = [('partner_id', '=', partner.id)]
        volunteering_times = request.env['volunteering_time'].search(domain, order='date desc')
        selected_year = int(selected_year) if str(selected_year).isdigit() else 0
        if selected_year:
            domain.append(('date', '>=', f'{selected_year}-01-01'))
            domain.append(('date', '<=', f'{selected_year}-12-31'))
        volunteering_years = sorted({date.year for date in volunteering_times.mapped('date')}, reverse=True)
        volunteering_times = volunteering_times.search(domain, order='date desc')
        total_hours = self._get_total_hours(volunteering_times.mapped("hours"))
        # list of {id, name}: an object would lose the order of the years
        years_filter = [{"id": "0", "name": _("All Years")}]
        years_filter += [{"id": str(year), "name": str(year)} for year in volunteering_years]
        year_filter_props = {
            "selectedYear": str(selected_year) if selected_year else "",
            "years": years_filter,
            "default": "0",
        }
        selected_year_query = {}
        if selected_year:
            selected_year_query = {"selected_year": selected_year}
        step = 12
        pager = request.website.pager(
            url='/my/volunteering',
            total=len(volunteering_times),
            page=page,
            step=step,
            url_args=selected_year_query
        )
        offset = pager['offset']
        volunteering_times = volunteering_times[offset:offset + step]
        volunteering_actions = request.env['volunteering_action'].search([])
        volunteering_places = request.env['volunteering_place'].search([])
        values = {
            "partner": partner,
            "volunteering_times": volunteering_times,
            "year_filter_props": year_filter_props,
            "total_hours": total_hours,
            "currentYear": fields.Date.context_today(request.env.user).year,
            "volunteering_actions": volunteering_actions,
            "volunteering_places": volunteering_places,
            'pager': pager,
            'page': 'my_volunteering_hours'
        }
        return request.render("volunteering_hours.portal_my_volunteering", values)

    def _get_total_hours(self, volunteering_hours):
        float_hours = sum(volunteering_hours)
        hours, minutes = divmod(float_hours * 60, 60)
        time_str = "{:02d}h{:02d}".format(int(hours), int(minutes))
        return time_str

    @route(["/my/volunteering/delete/<int:id>"], auth="user", website=True, type="json")
    def delete_volunteering_time(self, id=0, **kwargs):
        volunteering_time = request.env['volunteering_time'].browse(id).exists()
        current_year = fields.Date.context_today(request.env.user).year
        # the portal users have no delete right: check what the button checks
        # (own entry, current year) before deleting with sudo
        if (
            volunteering_time
            and volunteering_time.partner_id == request.env.user.partner_id
            and volunteering_time.date.year == current_year
        ):
            volunteering_time.sudo().unlink()
        return {
            'redirect_url': "/my/volunteering",
        }

    @route("/my/volunteering/new", auth="user", website=True, methods=['POST'])
    def new_volunteering_time(self, **kwargs):
        missing_fields = [field for field in self._required_fields() if not kwargs.get(field)]
        if missing_fields:
            raise ValidationError(_("Missing required fields: %s", ", ".join(missing_fields)))
        volunteering_action = self._browse_existing('volunteering_action', kwargs['action_id'])
        if not volunteering_action:
            raise ValidationError(_("Invalid action id: %s", kwargs['action_id']))
        volunteering_place = self._browse_existing('volunteering_place', kwargs['place_id'])
        if not volunteering_place:
            raise ValidationError(_("Invalid place id: %s", kwargs['place_id']))
        try:
            date = fields.Date.to_date(kwargs['date'])
            hours = float(str(kwargs['hours']).replace(',', '.'))
        except ValueError:
            raise ValidationError(_("Invalid date or hours."))
        # only the fields of the form: a member must not be able to create an
        # entry for another partner
        request.env['volunteering_time'].sudo().create({
            'date': date,
            'hours': hours,
            'action_id': volunteering_action.id,
            'place_id': volunteering_place.id,
            'partner_id': request.env.user.partner_id.id,
        })
        return request.redirect("/my/volunteering")

    def _browse_existing(self, model, record_id):
        if not str(record_id).isdigit():
            return request.env[model]
        return request.env[model].browse(int(record_id)).exists()

    def _required_fields(self):
        return ['date', 'hours', 'action_id', 'place_id']
