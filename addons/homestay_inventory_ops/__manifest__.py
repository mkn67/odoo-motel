{
    'name': 'Vận hành Kho & Mua hàng Nhà nghỉ',
    'version': '18.0.1.0.0',
    'category': 'Inventory',
    'summary': 'Yêu cầu mua hàng, xuất kho theo định mức (3 nhánh) và tích hợp Minibar',
    'author': 'ERP Project',
    'license': 'LGPL-3',
    'depends': ['homestay_booking', 'homestay_roles', 'purchase', 'stock'],
    'data': [
        'security/inventory_security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence.xml',
        'views/purchase_request_views.xml',
        'views/stock_request_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
}
