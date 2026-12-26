(() => {
    const colors = {
        available: '#0f7b4b',
        reserved: '#0b63b8',
        occupied: '#d84b31',
        to_clean: '#d97706',
        cleaning: '#0d9488',
        maintenance: '#7c3aed',
    };

    const number = (value) => {
        const parsed = Number(value);
        return Number.isFinite(parsed) ? parsed : 0;
    };

    const fieldText = (root, name) => {
        const field = root.querySelector(`[name="${name}"]`);
        if (!field) {
            return '';
        }
        const input = field.matches('textarea,input')
            ? field
            : field.querySelector('textarea,input');
        return (input ? input.value : field.textContent || '').trim();
    };

    const parsePayload = (root, name) => {
        const text = fieldText(root, name);
        if (!text) {
            return null;
        }
        try {
            return JSON.parse(text);
        } catch (_error) {
            return null;
        }
    };

    const formatCurrency = (value) => {
        if (value >= 1000000) {
            return `${(value / 1000000).toFixed(value >= 10000000 ? 0 : 1)}tr`;
        }
        if (value >= 1000) {
            return `${Math.round(value / 1000)}k`;
        }
        return String(Math.round(value));
    };

    const renderRoomChart = (root, payload) => {
        const states = [
            ['available', 'Sẵn sàng'],
            ['reserved', 'Đã đặt'],
            ['occupied', 'Đang có khách'],
            ['to_clean', 'Chờ dọn'],
            ['cleaning', 'Đang dọn'],
            ['maintenance', 'Bảo trì'],
        ].map(([key, label]) => ({
            key,
            label,
            value: number(payload.rooms[key]),
        }));
        const total = states.reduce((sum, state) => sum + state.value, 0);
        const donut = root.querySelector('[data-hp-room-donut]');
        const legend = root.querySelector('[data-hp-room-legend]');
        if (!donut || !legend) {
            return;
        }
        let cursor = 0;
        const segments = states.map((state) => {
            const start = cursor;
            cursor += total ? (state.value / total) * 100 : 0;
            return `${colors[state.key]} ${start}% ${cursor}%`;
        });
        donut.style.background = total
            ? `conic-gradient(${segments.join(',')})`
            : 'conic-gradient(#ece8e2 0 100%)';
        donut.innerHTML = `<div><strong>${payload.rooms.occupied}</strong><small>đang lưu trú</small></div>`;
        legend.innerHTML = states.map((state) => `
            <div>
                <i style="background:${colors[state.key]}"></i>
                <span>${state.label}</span>
                <strong>${state.value}</strong>
            </div>
        `).join('');
    };

    const renderRevenueChart = (root, values) => {
        const container = root.querySelector('[data-hp-revenue-bars]');
        if (!container) {
            return;
        }
        const normalized = values.map(number);
        const max = Math.max(...normalized, 1);
        const today = new Date();
        container.innerHTML = normalized.map((value, index) => {
            const date = new Date(today);
            date.setDate(today.getDate() - (6 - index));
            const height = Math.max(4, (value / max) * 100);
            const label = date.toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit' });
            return `
                <div class="hp-revenue-bar" title="${formatCurrency(value)}">
                    <span class="hp-revenue-value">${formatCurrency(value)}</span>
                    <i style="height:${height}%"></i>
                    <small>${label}</small>
                </div>
            `;
        }).join('');
    };

    const renderQueueChart = (root, payload) => {
        const container = root.querySelector('[data-hp-queue-bars]');
        if (!container) {
            return;
        }
        const items = [
            ['checkin', 'Check-in'],
            ['checkout', 'Trả phòng'],
            ['cleaning', 'Dọn phòng'],
            ['purchase', 'Yêu cầu mua'],
            ['stock', 'Yêu cầu xuất'],
            ['bill', 'Hóa đơn NCC'],
            ['ticket', 'Khiếu nại'],
            ['maintenance', 'Bảo trì'],
        ].map(([key, label]) => ({ label, value: number(payload[key]) }));
        const max = Math.max(...items.map((item) => item.value), 1);
        container.innerHTML = items.map((item) => `
            <div class="hp-queue-row">
                <span>${item.label}</span>
                <div><i style="width:${Math.max(item.value ? 3 : 0, (item.value / max) * 100)}%"></i></div>
                <strong>${item.value}</strong>
            </div>
        `).join('');
    };

    const renderDashboard = (root) => {
        const rawChart = fieldText(root, 'chart_payload');
        const rawQueue = fieldText(root, 'queue_payload');
        if (!rawChart || !rawQueue) {
            return;
        }
        const signature = `${rawChart}|${rawQueue}`;
        if (root.dataset.hpChartSig === signature) {
            return;
        }
        const chartPayload = parsePayload(root, 'chart_payload');
        const queuePayload = parsePayload(root, 'queue_payload');
        if (!chartPayload || !queuePayload) {
            return;
        }
        renderRoomChart(root, chartPayload);
        renderRevenueChart(root, chartPayload.revenues || []);
        renderQueueChart(root, queuePayload);
        root.dataset.hpChartSig = signature;
        root.dataset.hpChartReady = '1';
    };

    let scheduled;
    const scheduleScan = () => {
        window.clearTimeout(scheduled);
        scheduled = window.setTimeout(() => {
            document.querySelectorAll('.hp-operation-dashboard').forEach((root) => {
                renderDashboard(root);
            });
        }, 100);
    };

    scheduleScan();
    new MutationObserver(scheduleScan).observe(document.documentElement, {
        childList: true,
        subtree: true,
    });
})();
