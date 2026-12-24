{
    'name': 'Đặt phòng trực tuyến',
    'version': '18.0.1.2.0',
    'category': 'Website',
    'summary': 'Mini app đặt phòng trực tuyến phong cách boutique cho khách hàng',
    'license': 'LGPL-3',
    'depends': ['website', 'auth_signup', 'homestay_booking'],
    'data': [
        'views/booking_views.xml',
        'views/settings_views.xml',
        'views/signup_views.xml',
        'data/signup_config.xml',
        'views/website_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'homestay_website_booking/static/src/css/website.css',
            'homestay_website_booking/static/src/js/booking_app.js',
        ],
        'web.assets_backend': [
            'homestay_website_booking/static/src/css/backend.css',
            'homestay_website_booking/static/src/js/operation_dashboard.js',
        ],
    },
    'installable': True,
}
