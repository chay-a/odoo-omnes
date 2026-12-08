{
   'name': 'OMNES Theme',
   'category': 'Website/Theme',
   'version': '18.0.0.0.4',
   'depends': [
       'website',
       'account',
       'website_sale',
       # for the French translations of these modules in i18n/fr.po
       'website_event_membership_restriction',
       'website_event_require_login',
   ],
   'data': [
       'data/website.xml',
       'views/delivery_form_templates.xml',
       'views/report_invoice_templates.xml',
       'views/snippets/s_event.xml'
   ],
   'assets': {
        "web._assets_primary_variables": {
            "website_omnes/static/src/scss/primary_variables.scss"
        }
   },
}