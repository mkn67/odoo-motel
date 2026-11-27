{
    'name': 'Đặt phòng trực tuyến',
    'version': '18.0.1.0.0',
    'category': 'Website',
    'summary': 'Khách gửi yêu cầu đặt phòng và chuyển khoản tiền cọc',
    'license': 'LGPL-3',
    'depends': ['website', 'homestay_booking'],
    'data': [
        'views/booking_views.xml',
        'views/settings_views.xml',
        'views/website_templates.xml',
    ],
    'installable': True,
}
