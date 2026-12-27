def migrate(cr, version):
    cr.execute("""
        UPDATE homestay_booking AS booking
        SET website_transfer_reported_at = payment.payment_datetime
        FROM homestay_payment AS payment
        WHERE payment.booking_id = booking.id
          AND payment.registration_key = 'portal-full:' || booking.id
          AND booking.website_request
          AND booking.state IN ('draft', 'pending', 'confirmed', 'ready_checkin')
          AND booking.website_transfer_reported_at IS NULL
    """)
