// ===== NAV SCROLL EFFECT =====
const nav = document.querySelector('.nav');
if (nav) {
  window.addEventListener('scroll', () => {
    nav.classList.toggle('scrolled', window.scrollY > 20);
  });
}

// ===== MOBILE MENU =====
const navToggle = document.querySelector('.nav-toggle');
const mobileMenu = document.querySelector('.mobile-menu');
if (navToggle && mobileMenu) {
  navToggle.addEventListener('click', () => {
    mobileMenu.classList.toggle('open');
    const spans = navToggle.querySelectorAll('span');
    const isOpen = mobileMenu.classList.contains('open');
    if (isOpen) {
      spans[0].style.transform = 'rotate(45deg) translate(5px, 5px)';
      spans[1].style.opacity = '0';
      spans[2].style.transform = 'rotate(-45deg) translate(5px, -5px)';
    } else {
      spans.forEach(s => { s.style.transform = ''; s.style.opacity = ''; });
    }
  });
}

// ===== SEARCH TABS =====
document.querySelectorAll('.stab').forEach(tab => {
  tab.addEventListener('click', function() {
    document.querySelectorAll('.stab').forEach(t => t.classList.remove('active'));
    this.classList.add('active');
  });
});

// ===== DESTINATION TAGS =====
document.querySelectorAll('.dest-tag').forEach(tag => {
  tag.addEventListener('click', function() {
    document.querySelectorAll('.dest-tag').forEach(t => t.classList.remove('active'));
    this.classList.add('active');
  });
});

// ===== RANKING TABS =====
document.querySelectorAll('.rtab').forEach(tab => {
  tab.addEventListener('click', function() {
    document.querySelectorAll('.rtab').forEach(t => t.classList.remove('active'));
    this.classList.add('active');
  });
});

// ===== GENERIC TABS =====
document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', function() {
    const tabsWrap = this.closest('.tabs-wrap');
    const targetId = this.dataset.tab;
    if (!targetId) return;
    tabsWrap.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    this.classList.add('active');
    const section = this.closest('section') || document;
    section.querySelectorAll('.tab-panel').forEach(p => p.classList.remove('active'));
    const target = document.getElementById(targetId);
    if (target) target.classList.add('active');
  });
});

// ===== SCROLL REVEAL =====
const observerOpts = { threshold: 0.12, rootMargin: '0px 0px -40px 0px' };
const revealObserver = new IntersectionObserver((entries) => {
  entries.forEach(entry => {
    if (entry.isIntersecting) {
      entry.target.style.opacity = '1';
      entry.target.style.transform = 'translateY(0)';
      revealObserver.unobserve(entry.target);
    }
  });
}, observerOpts);

document.querySelectorAll('.service-card, .gig-card, .how-step, .testimonial-card').forEach((el, i) => {
  el.style.opacity = '0';
  el.style.transform = 'translateY(24px)';
  el.style.transition = `opacity 0.6s ${i * 0.08}s ease, transform 0.6s ${i * 0.08}s ease`;
  revealObserver.observe(el);
});

// ===== COUNTER ANIMATION =====
function animateCounter(el) {
  const target = parseFloat(el.dataset.target);
  const suffix = el.dataset.suffix || '';
  const duration = 1800;
  const start = performance.now();
  const update = (now) => {
    const progress = Math.min((now - start) / duration, 1);
    const ease = 1 - Math.pow(1 - progress, 3);
    const current = target * ease;
    el.textContent = (target % 1 === 0 ? Math.floor(current) : current.toFixed(1)) + suffix;
    if (progress < 1) requestAnimationFrame(update);
  };
  requestAnimationFrame(update);
}

const counterObserver = new IntersectionObserver((entries) => {
  entries.forEach(entry => {
    if (entry.isIntersecting) {
      animateCounter(entry.target);
      counterObserver.unobserve(entry.target);
    }
  });
}, { threshold: 0.5 });

document.querySelectorAll('[data-target]').forEach(el => counterObserver.observe(el));

// ===== ACTIVE NAV LINK =====
const currentPage = window.location.pathname.split('/').pop() || 'index.html';
document.querySelectorAll('.nav-links a').forEach(link => {
  const href = link.getAttribute('href');
  if (href === currentPage || (currentPage === '' && href === 'index.html')) {
    link.classList.add('active');
  }
});

// ===== BOOKING MODAL =====
function openBooking(gigName) {
  const modal = document.getElementById('booking-modal');
  if (modal) {
    document.getElementById('booking-gig-name').textContent = gigName || 'Service';
    modal.style.display = 'flex';
    document.body.style.overflow = 'hidden';
  }
}
function closeBooking() {
  const modal = document.getElementById('booking-modal');
  if (modal) {
    modal.style.display = 'none';
    document.body.style.overflow = '';
  }
}
window.addEventListener('click', e => {
  const modal = document.getElementById('booking-modal');
  if (modal && e.target === modal) closeBooking();
});
