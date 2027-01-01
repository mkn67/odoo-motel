(function () {
    'use strict';

    function formatVND(amount) {
        const num = Math.round(Number(amount) || 0);
        return num.toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.') + ' ₫';
    }

    function toLocalDatetimeInputValue(date) {
        const pad = (n) => String(n).padStart(2, '0');
        return (
            date.getFullYear() + '-' +
            pad(date.getMonth() + 1) + '-' +
            pad(date.getDate()) + 'T' +
            pad(date.getHours()) + ':' +
            pad(date.getMinutes())
        );
    }

    function initPresets() {
        const startInput = document.querySelector('#hpSearchStart');
        const endInput = document.querySelector('#hpSearchEnd');
        const typeSelect = document.querySelector('#hpSearchPricing');
        if (!startInput || !endInput) return;

        document.querySelectorAll('[data-hp-preset]').forEach((btn) => {
            btn.addEventListener('click', () => {
                const preset = btn.dataset.hpPreset;
                const now = new Date();
                const start = new Date(now);
                const end = new Date(now);

                if (preset === 'tonight') {
                    // Default check-in 14:00 today (or next rounded hour if past 13:30), checkout 12:00 next day
                    if (now.getHours() >= 13) {
                        start.setHours(now.getHours() + 1, 0, 0, 0);
                    } else {
                        start.setHours(14, 0, 0, 0);
                    }
                    end.setTime(start.getTime());
                    end.setDate(start.getDate() + 1);
                    end.setHours(12, 0, 0, 0);
                    if (typeSelect) typeSelect.value = 'overnight';
                } else if (preset === '2h') {
                    start.setHours(now.getHours() + 1, 0, 0, 0);
                    end.setTime(start.getTime() + 2 * 60 * 60 * 1000);
                    if (typeSelect) typeSelect.value = 'hourly';
                } else if (preset === 'weekend') {
                    const day = now.getDay();
                    const daysUntilFri = (5 - day + 7) % 7 || 7;
                    start.setDate(now.getDate() + daysUntilFri);
                    start.setHours(14, 0, 0, 0);
                    end.setTime(start.getTime());
                    end.setDate(start.getDate() + 2);
                    end.setHours(12, 0, 0, 0);
                    if (typeSelect) typeSelect.value = 'daily';
                }

                startInput.value = toLocalDatetimeInputValue(start);
                endInput.value = toLocalDatetimeInputValue(end);
                startInput.dispatchEvent(new Event('change'));
                endInput.dispatchEvent(new Event('change'));

                document.querySelectorAll('[data-hp-preset]').forEach((el) => el.classList.remove('active'));
                btn.classList.add('active');
            });
        });
    }

    function initFilters() {
        const grid = document.querySelector('#hpRoomsGrid');
        if (!grid) return;

        const typeFilter = document.querySelector('#hpRoomTypeFilter');
        const capFilter = document.querySelector('#hpCapacityFilter');
        const sortSelect = document.querySelector('#hpSortSelect');
        const countEl = document.querySelector('#hpRoomCount');
        const emptyEl = document.querySelector('#hpFilterEmpty');

        const cards = Array.from(grid.querySelectorAll('.hp-room-col'));
        cards.forEach((card, idx) => { card.dataset.origIndex = String(idx); });

        function apply() {
            const typeVal = typeFilter ? typeFilter.value : 'all';
            const minCap = capFilter ? Number(capFilter.value || 0) : 0;
            const sortVal = sortSelect ? sortSelect.value : 'default';

            let visible = 0;
            cards.forEach((card) => {
                const matchType = typeVal === 'all' || card.dataset.roomType === typeVal;
                const matchCap = Number(card.dataset.capacity || 0) >= minCap;
                const show = matchType && matchCap;
                card.hidden = !show;
                if (show) visible += 1;
            });

            const sorted = cards.slice().sort((a, b) => {
                if (sortVal === 'asc') {
                    return Number(a.dataset.price || 0) - Number(b.dataset.price || 0);
                }
                if (sortVal === 'desc') {
                    return Number(b.dataset.price || 0) - Number(a.dataset.price || 0);
                }
                return Number(a.dataset.origIndex || 0) - Number(b.dataset.origIndex || 0);
            });
            sorted.forEach((card) => grid.appendChild(card));

            if (countEl) countEl.textContent = String(visible);
            if (emptyEl) emptyEl.hidden = visible !== 0;
        }

        [typeFilter, capFilter, sortSelect].forEach((el) => {
            if (el) el.addEventListener('change', apply);
        });
    }

    function initBookingDialog() {
        const dialog = document.querySelector('#hpBookingDialog');
        if (!dialog) return;

        const closeBtn = dialog.querySelector('[data-hp-dialog-close]');
        const paymentSelect = dialog.querySelector('#hpModalPaymentChoice');
        const roomIdInput = dialog.querySelector('#hpModalRoomId');

        const titleEl = dialog.querySelector('#hpModalRoomName');
        const metaEl = dialog.querySelector('#hpModalRoomMeta');
        const rateEl = dialog.querySelector('#hpModalRate');
        const unitsEl = dialog.querySelector('#hpModalUnits');
        const subtotalEl = dialog.querySelector('#hpModalSubtotal');
        const payableEl = dialog.querySelector('#hpModalPayable');
        const payableLabelEl = dialog.querySelector('#hpModalPayableLabel');
        const mainImgEl = dialog.querySelector('#hpModalMainImg');
        const thumbsEl = dialog.querySelector('#hpModalThumbs');

        let currentSubtotal = 0;

        function renderGallery(galleryRaw, roomName) {
            if (!mainImgEl || !thumbsEl) return;
            const urls = (galleryRaw || '').split('|').map((u) => u.trim()).filter(Boolean);
            thumbsEl.innerHTML = '';
            if (!urls.length) {
                mainImgEl.hidden = true;
                thumbsEl.hidden = true;
                return;
            }
            mainImgEl.hidden = false;
            mainImgEl.src = urls[0];
            mainImgEl.alt = roomName || 'Ảnh phòng';
            if (urls.length <= 1) {
                thumbsEl.hidden = true;
                return;
            }
            thumbsEl.hidden = false;
            urls.forEach((url, idx) => {
                const btn = document.createElement('button');
                btn.type = 'button';
                btn.className = 'hp-thumb-btn' + (idx === 0 ? ' active' : '');
                btn.setAttribute('aria-label', 'Xem ảnh ' + (idx + 1));
                const img = document.createElement('img');
                img.src = url;
                img.alt = (roomName || 'Phòng') + ' - ảnh ' + (idx + 1);
                btn.appendChild(img);
                btn.addEventListener('click', () => {
                    mainImgEl.src = url;
                    thumbsEl.querySelectorAll('.hp-thumb-btn').forEach((el) => el.classList.remove('active'));
                    btn.classList.add('active');
                });
                thumbsEl.appendChild(btn);
            });
        }

        function updatePayable() {
            if (!payableEl || !payableLabelEl) return;
            payableLabelEl.textContent = 'Tổng thanh toán (100%)';
            payableEl.textContent = formatVND(currentSubtotal);
        }

        document.querySelectorAll('[data-hp-book]').forEach((btn) => {
            btn.addEventListener('click', () => {
                const d = btn.dataset;
                const rate = Number(d.rate || 0);
                const units = Number(d.units || 1);
                currentSubtotal = rate * units;

                if (roomIdInput) roomIdInput.value = d.roomId || '';
                if (titleEl) titleEl.textContent = d.roomName || '';
                if (metaEl) {
                    metaEl.textContent =
                        'Mã ' + (d.roomCode || '') +
                        ' · ' + (d.roomTypeLabel || '') +
                        ' · Tầng ' + (d.floor || '1') +
                        ' · Tối đa ' + (d.capacity || '2') + ' khách';
                }
                if (rateEl) rateEl.textContent = formatVND(rate) + ' / ' + (d.unitLabel || 'đêm');
                if (unitsEl) unitsEl.textContent = units + ' ' + (d.unitLabel || 'đêm');
                if (subtotalEl) subtotalEl.textContent = formatVND(currentSubtotal);
                renderGallery(d.gallery, d.roomName);
                updatePayable();

                if (typeof dialog.showModal === 'function') {
                    dialog.showModal();
                } else {
                    dialog.setAttribute('open', 'open');
                }
            });
        });

        if (paymentSelect) {
            paymentSelect.addEventListener('change', updatePayable);
        }

        if (closeBtn) {
            closeBtn.addEventListener('click', () => {
                if (typeof dialog.close === 'function') dialog.close();
                else dialog.removeAttribute('open');
            });
        }

        dialog.addEventListener('click', (e) => {
            if (e.target === dialog) {
                if (typeof dialog.close === 'function') dialog.close();
                else dialog.removeAttribute('open');
            }
        });
    }

    function initCopyButtons() {
        document.querySelectorAll('[data-hp-copy]').forEach((btn) => {
            btn.addEventListener('click', async () => {
                const text = btn.dataset.hpCopy || '';
                const orig = btn.textContent;
                try {
                    if (navigator.clipboard && navigator.clipboard.writeText) {
                        await navigator.clipboard.writeText(text);
                    } else {
                        const tmp = document.createElement('textarea');
                        tmp.value = text;
                        tmp.style.position = 'fixed';
                        tmp.style.opacity = '0';
                        document.body.appendChild(tmp);
                        tmp.select();
                        document.execCommand('copy');
                        tmp.remove();
                    }
                    btn.textContent = 'Đã sao chép ✓';
                    btn.classList.add('is-copied');
                    setTimeout(() => {
                        btn.textContent = orig;
                        btn.classList.remove('is-copied');
                    }, 2000);
                } catch (_) {
                    btn.textContent = 'Hãy bôi đen để chép';
                }
            });
        });
    }

    function initRoomDetail() {
        const mainImg = document.querySelector('#hpDetailMainImg');
        const thumbs = document.querySelectorAll('#hpDetailThumbs .hp-thumb-btn');
        if (mainImg && thumbs.length) {
            thumbs.forEach((btn) => {
                btn.addEventListener('click', () => {
                    const url = btn.dataset.imgSrc;
                    if (url) mainImg.src = url;
                    thumbs.forEach((el) => el.classList.remove('active'));
                    btn.classList.add('active');
                });
            });
        }

        const box = document.querySelector('#hpDetailBookingBox');
        if (!box) return;

        const startInput = box.querySelector('#hpSearchStart');
        const endInput = box.querySelector('#hpSearchEnd');
        const pricingSelect = box.querySelector('#hpSearchPricing');
        const paymentSelect = box.querySelector('#hpDetailPaymentChoice');

        const unitPriceEl = box.querySelector('#hpDetailUnitPrice');
        const unitLabelEl = box.querySelector('#hpDetailUnitLabel');
        const unitsEl = box.querySelector('#hpDetailUnits');
        const subtotalEl = box.querySelector('#hpDetailSubtotal');
        const payableLabelEl = box.querySelector('#hpDetailPayableLabel');
        const payableEl = box.querySelector('#hpDetailPayable');

        const rates = {
            hourly: Number(box.dataset.rateHourly || 0),
            overnight: Number(box.dataset.rateOvernight || 0),
            daily: Number(box.dataset.rateDaily || box.dataset.rateOvernight || 0),
        };
        const roomId = box.closest('form') ? box.closest('form').querySelector('[name="room_id"]')?.value : '';
        const unitLabels = {
            hourly: 'giờ',
            overnight: 'đêm',
            daily: 'ngày',
        };

        function recalc() {
            const pType = pricingSelect ? pricingSelect.value : 'overnight';
            const rate = rates[pType] || rates.overnight || 0;
            const uLabel = unitLabels[pType] || 'đêm';
            if (unitPriceEl) unitPriceEl.textContent = formatVND(rate);
            if (unitLabelEl) unitLabelEl.textContent = '/ ' + uLabel;

            let units = 1;
            if (startInput && endInput && startInput.value && endInput.value) {
                const startMs = new Date(startInput.value).getTime();
                const endMs = new Date(endInput.value).getTime();
                if (!isNaN(startMs) && !isNaN(endMs) && endMs > startMs) {
                    const hours = (endMs - startMs) / 3600000;
                    units = pType === 'hourly' ? Math.max(1, Math.ceil(hours)) : Math.max(1, Math.ceil(hours / 24));
                }
            }
            const subtotal = rate * units;
            const choice = 'full';
            const payable = subtotal;

            if (unitsEl) unitsEl.textContent = units + ' ' + uLabel;
            if (subtotalEl) subtotalEl.textContent = formatVND(subtotal);
            if (payableLabelEl) {
                payableLabelEl.textContent = 'Cần thanh toán (100%)';
            }
            if (payableEl) payableEl.textContent = formatVND(payable);

            if (roomId && startInput?.value && endInput?.value) {
                fetch('/dat-phong/bao-gia', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        jsonrpc: '2.0',
                        id: Date.now(),
                        params: {
                            room_id: roomId,
                            start: startInput.value,
                            end: endInput.value,
                            pricing_type: pType,
                            payment_choice: choice,
                        },
                    }),
                }).then((response) => response.json()).then((payload) => {
                    const quote = payload.result;
                    if (!quote?.ok) return;
                    if (unitPriceEl) unitPriceEl.textContent = formatVND(quote.rate);
                    if (unitLabelEl) unitLabelEl.textContent = '/ ' + (quote.unit_label || uLabel);
                    if (unitsEl) unitsEl.textContent = quote.units + ' ' + (quote.unit_label || uLabel);
                    if (subtotalEl) subtotalEl.textContent = formatVND(quote.subtotal);
                    if (payableEl) payableEl.textContent = formatVND(quote.payable);
                }).catch(() => {});
            }
        }

        [startInput, endInput, pricingSelect, paymentSelect].forEach((el) => {
            if (el) {
                el.addEventListener('change', recalc);
                el.addEventListener('input', recalc);
            }
        });
        recalc();
    }

    function initPaymentCountdown() {
        const banners = document.querySelectorAll('[data-hp-countdown-until]');
        if (!banners.length) return;

        banners.forEach((banner) => {
            const deadlineStr = banner.dataset.hpCountdownUntil;
            if (!deadlineStr) return;
            const deadlineMs = new Date(deadlineStr).getTime();
            if (isNaN(deadlineMs)) return;

            const valueEl = banner.querySelector('[data-hp-countdown-value]');
            const textEl = banner.querySelector('[data-hp-countdown-text]');
            const submitBtn = document.querySelector('[data-hp-payment-submit]');
            const shouldReload = banner.dataset.hpCountdownReload === '1';
            let reloaded = false;

            const pad = (n) => String(n).padStart(2, '0');

            function tick() {
                const remainSec = Math.max(0, Math.floor((deadlineMs - Date.now()) / 1000));
                const mins = Math.floor(remainSec / 60);
                const secs = remainSec % 60;

                if (valueEl) {
                    valueEl.textContent = pad(mins) + ':' + pad(secs);
                }

                if (remainSec <= 180 && remainSec > 0) {
                    banner.classList.add('is-urgent');
                }

                if (remainSec <= 0) {
                    banner.classList.remove('is-urgent');
                    banner.classList.add('is-expired');
                    if (textEl) {
                        textEl.textContent = 'Đã hết thời gian thanh toán (15 phút) — đơn đang được hủy tự động';
                    }
                    if (submitBtn) {
                        submitBtn.disabled = true;
                        submitBtn.textContent = 'Đã hết hạn thanh toán';
                    }
                    if (shouldReload && !reloaded) {
                        reloaded = true;
                        window.setTimeout(() => window.location.reload(), 1500);
                    }
                    return false;
                }
                return true;
            }

            if (tick()) {
                const timer = window.setInterval(() => {
                    if (!tick()) window.clearInterval(timer);
                }, 1000);
            }
        });
    }

    function initBookingApp() {
        initPresets();
        initFilters();
        initBookingDialog();
        initRoomDetail();
        initCopyButtons();
        initPaymentCountdown();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initBookingApp, {once: true});
    } else {
        initBookingApp();
    }
})();
