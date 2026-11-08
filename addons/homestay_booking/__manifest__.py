{
    'name': 'Quản Lý Nhà Nghỉ',
    'version': '18.0.1.0.0',
    'category': 'Hospitality',
    'summary': 'Quản lý phòng, phiếu thuê và lưu trú nhà nghỉ',
    'author': 'ERP Project',
    'license': 'LGPL-3',
    'depends': ['base'],
    'data': [
        'security/homestay_security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence.xml',
        'views/room_views.xml',
        'views/booking_views.xml',
        'views/menus.xml',
    ],
    'demo': [
        'demo/demo.xml',
    ],
    'installable': True,
    'application': True,
}
