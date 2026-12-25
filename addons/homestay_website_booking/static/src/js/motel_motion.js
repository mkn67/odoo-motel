/* ==========================================================================
   MotelHub / Hoa Phượng — Lightweight Motion Enhancements (Zero Dependencies)
   - Staggered fade-up reveal via IntersectionObserver (progressive enhancement)
   - Subtle price-update pulse via MutationObserver
   ========================================================================== */
(function () {
    'use strict';

    const prefersReduced =
        window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    function initReveal() {
        const targets = Array.from(
            document.querySelectorAll('.hp-room-col, .hp-featured-grid > div, .hp-cat-card, .hp-kpi-card')
        );
        if (!targets.length || prefersReduced || !('IntersectionObserver' in window)) {
            return;
        }

        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        entry.target.classList.remove('motel-reveal-pending');
                        entry.target.classList.add('is-visible');
                        observer.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.08, rootMargin: '0px 0px -24px 0px' }
        );

        targets.forEach((el, index) => {
            el.classList.add('motel-reveal');
            el.style.setProperty('--motel-stagger', String(index % 6));
            const rect = el.getBoundingClientRect();
            if (rect.top > window.innerHeight * 0.95) {
                el.classList.add('motel-reveal-pending');
                observer.observe(el);
            } else {
                el.classList.add('is-visible');
            }
        });

        // Safety fallback so nothing ever stays hidden
        window.setTimeout(() => {
            targets.forEach((el) => {
                el.classList.remove('motel-reveal-pending');
                el.classList.add('is-visible');
            });
        }, 1200);
    }

    function pulseElement(el) {
        if (!el || prefersReduced) {
            return;
        }
        el.classList.remove('motel-price-pulse');
        // Force reflow to restart animation cleanly
        void el.offsetWidth;
        el.classList.add('motel-price-pulse');
    }

    function initPricePulse() {
        if (prefersReduced || !('MutationObserver' in window)) {
            return;
        }
        const ids = ['hpDetailSubtotal', 'hpDetailPayable', 'hpModalSubtotal', 'hpModalPayable'];
        ids.forEach((id) => {
            const el = document.getElementById(id);
            if (!el) {
                return;
            }
            let lastText = (el.textContent || '').trim();
            const observer = new MutationObserver(() => {
                const nextText = (el.textContent || '').trim();
                if (nextText && nextText !== lastText && nextText !== '0 ₫') {
                    lastText = nextText;
                    pulseElement(el);
                }
            });
            observer.observe(el, { childList: true, characterData: true, subtree: true });
        });
    }

    function init() {
        initReveal();
        initPricePulse();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
