def migrate(cr, version):
    cr.execute("""
        UPDATE homestay_complaint SET state = 'acceptance'
        WHERE ticket_type = 'maintenance' AND state = 'resolved'
    """)
