{
    'name': 'Nhà nghỉ - Liên kết hóa đơn & Đối soát FI-AR',
    'version': '18.0.2.1.0',
    'license': 'LGPL-3',
    'depends': ['homestay_booking', 'account'],
    'data': [
        'security/homestay_account_security.xml',
        'security/ir.model.access.csv',
        'data/ir_sequence.xml',
        'views/booking_views.xml',
        'views/account_move_views.xml',
        'views/cash_handover_views.xml',
        'views/reconciliation_views.xml',
    ],
    'installable': True,
}
