def migrate(cr, version):
    cr.execute("""
        UPDATE homestay_purchase_request
           SET state = 'to_approve'
         WHERE state = 'warehouse_check'
    """)
    cr.execute("""
        UPDATE account_move
           SET homestay_payment_stage = CASE
                   WHEN jsonb_typeof(homestay_match_data) = 'object' THEN 'matched'
                   ELSE 'to_match'
               END
         WHERE move_type = 'in_invoice'
           AND homestay_payment_stage IN ('requested', 'approved', 'rejected')
    """)
