FROM docker.io/library/odoo:18.0

USER root

COPY addons/homestay_booking /mnt/extra-addons/homestay_booking

RUN chown -R odoo:odoo /mnt/extra-addons/homestay_booking

USER odoo
