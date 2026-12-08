{
   'name': 'Volunteering Hours',
   'version': '18.0.0.0.2',
   'depends': ['portal', 'website'],
    "application": True,
    "installable": True,
    "data": [
        "security/ir.model.access.csv",
        "security/volunteering_security.xml",
        "views/volunteering_time_views.xml",
        "views/volunteering_action_views.xml",
        "views/volunteering_place_views.xml",
        "views/menu_views.xml",
        "views/portal_templates.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "volunteering_hours/static/src/public_components/**/*",
        ],
    },
    "icon": "/volunteering_hours/static/description/icon.png",
}