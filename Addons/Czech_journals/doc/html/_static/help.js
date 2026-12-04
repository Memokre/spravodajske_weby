document.addEventListener('DOMContentLoaded', () => {
    const activeItem = document.querySelector('.sidebar-nav-item.active');
    if (activeItem) {
        activeItem.scrollIntoView({ block: 'center', inline: 'nearest' });
    }

    if (window.location.hash && window.location.pathname.endsWith('index.html')) {
        const hash = window.location.hash.replace('#', '').toLowerCase();
        const targetLink = document.querySelector(`.sidebar-nav-item a[href*="${hash}.html"]`);
        if (targetLink) {
            window.location.replace(targetLink.getAttribute('href'));
        }
    }

    const modal = document.getElementById('lightbox-modal');
    const modalImg = document.getElementById('lightbox-img');
    const modalClose = document.getElementById('lightbox-close');

    if (modal && modalImg) {
        document.querySelectorAll('.article-content img, .doc-figure img').forEach((img) => {
            img.addEventListener('click', () => {
                modalImg.src = img.src;
                modal.classList.add('active');
            });
        });

        const closeModal = () => {
            modal.classList.remove('active');
            modalImg.src = '';
        };

        if (modalClose) {
            modalClose.addEventListener('click', closeModal);
        }

        modal.addEventListener('click', (e) => {
            if (e.target !== modalImg) {
                closeModal();
            }
        });

        document.addEventListener('keydown', (e) => {
            if (e.key === 'Escape' && modal.classList.contains('active')) {
                closeModal();
            }
        });
    }
});
