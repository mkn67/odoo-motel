{
    'name': 'Đặt phòng trực tuyến',
    'version': '18.0.1.1.0',
    'category': 'Website',
    'summary': 'Khách gửi yêu cầu đặt phòng và chuyển khoản tiền cọc',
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
        'web.assets_frontend': ['homestay_website_booking/static/src/css/website.css'],
        'web.assets_backend': ['homestay_website_booking/static/src/css/backend.css'],
    },
    'installable': True,
}
