document.querySelectorAll('.haptic-call-switch[data-href]').forEach((input) => {
    input.addEventListener('change', () => {
        const href = input.dataset.href;
        if (!href) return;
        setTimeout(() => {
            window.location.assign(href);
        }, 35);
    });
});

window.addEventListener('pageshow', () => {
    document.querySelectorAll('.haptic-call-switch').forEach((el) => {
        el.checked = false;
    });
});
