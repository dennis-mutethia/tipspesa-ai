
// Odd button selection (add to betslip)
document.querySelectorAll('.odd-btn').forEach(btn => {
    btn.addEventListener('click', () => {
        btn.classList.toggle('selected');
        const count = document.querySelectorAll('.odd-btn.selected').length;
        document.querySelector('.betslip-count').textContent = count;
        const float = document.querySelector('.betslip-float');
        float.style.background = count > 0 ? '#b8111e' : '#E41827';
    });
});

// Sport tab switching
document.querySelectorAll('.sport-tab').forEach(tab => {
    tab.addEventListener('click', () => {
        document.querySelectorAll('.sport-tab').forEach(t => t.classList.remove('active'));
        tab.classList.add('active');
    });
});

// Filter tabs
document.querySelectorAll('.filter-tab').forEach(tab => {
    tab.addEventListener('click', () => {
        document.querySelectorAll('.filter-tab').forEach(t => t.classList.remove('active'));
        tab.classList.add('active');
    });
});

// Bottom nav
document.querySelectorAll('.nav-item').forEach(item => {
    item.addEventListener('click', () => {
        document.querySelectorAll('.nav-item').forEach(n => n.classList.remove('active'));
        item.classList.add('active');
    });
});

// Selected odd button style
const style = document.createElement('style');
style.textContent = '.odd-btn.selected { background: #E41827 !important; border-color: #E41827 !important; } .odd-btn.selected .odd-value { color: #fff !important; }';
document.head.appendChild(style);

