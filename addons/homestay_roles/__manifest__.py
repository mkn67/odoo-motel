{
    'name': 'Nhà nghỉ - Quyền kho, mua hàng và kế toán',
    'version': '18.0.1.1.0',
    'license': 'LGPL-3',
    'depends': ['homestay_booking', 'stock', 'purchase', 'account', 'website', 'spreadsheet_dashboard'],
    'data': [
        'security/role_inheritance.xml',
        'security/menu_restrictions.xml',
    ],
    'installable': True,
}
