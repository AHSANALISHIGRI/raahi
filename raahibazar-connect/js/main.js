// ============================================
//   RaahiBazar — Complete JavaScript
//   All features: nav, map, filters, chat,
//   booking modal, wishlist, toast, currency
// ============================================

(function migrateLegacyRaahiPK() {
  try {
    var legacyUser = localStorage.getItem('raahipk_user');
    if (legacyUser && !localStorage.getItem('raahibazar_user')) {
      localStorage.setItem('raahibazar_user', legacyUser);
    }
    localStorage.removeItem('raahipk_user');
    var legacySaved = localStorage.getItem('RaahiPK_saved');
    if (legacySaved && !localStorage.getItem('RaahiBazar_saved')) {
      localStorage.setItem('RaahiBazar_saved', legacySaved);
    }
    localStorage.removeItem('RaahiPK_saved');
  } catch (e) { /* ignore */ }
})();

const API = (typeof window.BACKEND==='string'?window.BACKEND:((location.protocol==='file:'||/^550\d$/.test(location.port))?'http://localhost:5000':''));

// ===== GLOBAL STATE =====
let allGigs       = [];
let savedGigs     = JSON.parse(localStorage.getItem('RaahiBazar_saved') || '[]');
let currentUser   = JSON.parse(localStorage.getItem('raahibazar_user')  || 'null');
let activeCurrency = 'PKR';

const CAT_ICONS    = { hotel:'🏨', guide:'🧭', transport:'🚙', homestay:'🏡', worker:'⚡', food:'🍲', photography:'📷', cleaning:'🧹', events:'🎪', other:'🛎️' };
const CAT_COLORS   = { hotel:'#1b4d7e', guide:'#c8882a', transport:'#2e6e45', homestay:'#a03c32', worker:'#be8c14', food:'#6040a0', photography:'#1e788c', cleaning:'#2e6e45', events:'#6040a0', other:'#888' };
const COUNTRY_FLAGS = { 'Pakistan':'🇵🇰' };

// ===== NAV =====
const navEl = document.querySelector('.nav');
if(navEl) window.addEventListener('scroll', () => navEl.classList.toggle('scrolled', window.scrollY > 20));

const navToggle  = document.getElementById('navToggle');
const mobileMenu = document.getElementById('mobileMenu');
if(navToggle && mobileMenu){
  navToggle.addEventListener('click', () => {
    const open = mobileMenu.classList.toggle('open');
    const spans = navToggle.querySelectorAll('span');
    if(open){ spans[0].style.transform='rotate(45deg) translate(5px,5px)'; spans[1].style.opacity='0'; spans[2].style.transform='rotate(-45deg) translate(5px,-5px)'; }
    else { spans.forEach(s=>{ s.style.transform=''; s.style.opacity=''; }); }
  });
}

// ===== ACTIVE NAV LINK =====
const page = window.location.pathname.split('/').pop() || 'index.html';
document.querySelectorAll('.nav-links a').forEach(a => {
  if(a.getAttribute('href') === page) a.classList.add('active');
});

// ===== TOAST NOTIFICATIONS =====
function showToast(msg, type='info', duration=3500){
  let container = document.querySelector('.toast-container');
  if(!container){ container = document.createElement('div'); container.className='toast-container'; document.body.appendChild(container); }
  const icons = { success:'✅', error:'❌', info:'ℹ️' };
  const toast  = document.createElement('div');
  toast.className = `toast ${type}`;
  toast.innerHTML = `<span class="toast-icon">${icons[type]||'ℹ️'}</span><span>${msg}</span><button class="toast-close" onclick="this.parentElement.remove()">×</button>`;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), duration);
}

// ===== PAKISTAN CURRENCY =====
function convertPrice(amount){
  return 'Rs ' + Number(amount || 0).toLocaleString('en-PK');
}
function setCurrency(){
  activeCurrency = 'PKR';
  localStorage.setItem('RaahiBazar_currency', 'PKR');
  document.querySelectorAll('[data-price]').forEach(el => {
    el.textContent = convertPrice(parseFloat(el.dataset.price));
  });
}
window.addEventListener('DOMContentLoaded', () => {
  activeCurrency = 'PKR';
  localStorage.setItem('RaahiBazar_currency', 'PKR');
});

// ===== SEARCH TABS =====
document.querySelectorAll('.stab').forEach(tab => {
  tab.addEventListener('click', function(){
    document.querySelectorAll('.stab').forEach(t => t.classList.remove('active'));
    this.classList.add('active');
    const cat = this.dataset.category || '';
    if(typeof loadGigs === 'function') loadGigs('', cat);
  });
});

// ===== DESTINATION TAGS =====
document.querySelectorAll('.dest-tag').forEach(tag => {
  tag.addEventListener('click', function(){
    document.querySelectorAll('.dest-tag').forEach(t => t.classList.remove('active'));
    this.classList.add('active');
    const country = this.dataset.country || '';
    if(typeof loadGigs === 'function') loadGigs(country, '');
  });
});

// ===== WISHLIST / SAVE GIGS =====
function toggleSave(gigId, btn){
  const idx = savedGigs.indexOf(gigId);
  if(idx === -1){
    savedGigs.push(gigId);
    if(btn){ btn.classList.add('saved'); btn.textContent='❤️'; }
    showToast('Saved to wishlist!', 'success');
  } else {
    savedGigs.splice(idx, 1);
    if(btn){ btn.classList.remove('saved'); btn.textContent='🤍'; }
    showToast('Removed from wishlist', 'info');
  }
  localStorage.setItem('RaahiBazar_saved', JSON.stringify(savedGigs));
}
function isSaved(gigId){ return savedGigs.includes(gigId); }

// ===== BOOKING MODAL =====
let currentBookingGig = null;
let discountRequestActive = false;
function openBookingModal(gig){
  currentBookingGig = gig;
  const modal = document.getElementById('bookingModal');
  if(!modal) return;
  discountRequestActive = false;
  const discountWrap = document.getElementById('bm-discount-request');
  const offerWrap = document.getElementById('bm-discount-offer-wrap');
  const offerInput = document.getElementById('bm-discount-offer');
  const discountButton = document.getElementById('bm-discount-toggle');
  if(discountWrap) discountWrap.style.display = gig.accept_discount_requests ? 'block' : 'none';
  if(offerWrap) offerWrap.style.display = 'none';
  if(offerInput) offerInput.value = '';
  if(discountButton) discountButton.textContent = 'Ask for Discount';
  document.getElementById('bm-title').textContent    = gig.title;
  document.getElementById('bm-category').textContent = gig.category;
  document.getElementById('bm-price').textContent    = convertPrice(gig.price) + ' ' + gig.price_unit;
  updateBookingPrice();
  modal.classList.add('open');
  document.body.style.overflow = 'hidden';
}
function toggleGigDiscountRequest(){
  discountRequestActive = !discountRequestActive;
  const offerWrap = document.getElementById('bm-discount-offer-wrap');
  const discountButton = document.getElementById('bm-discount-toggle');
  if(offerWrap) offerWrap.style.display = discountRequestActive ? 'block' : 'none';
  if(discountButton) discountButton.textContent = discountRequestActive ? 'Cancel Discount Request' : 'Ask for Discount';
}
function closeBookingModal(){
  const modal = document.getElementById('bookingModal');
  if(modal){ modal.classList.remove('open'); document.body.style.overflow = ''; }
}
function updateBookingPrice(){
  if(!currentBookingGig) return;
  const nights  = parseInt(document.getElementById('bm-nights')?.value || 1);
  const guests  = parseInt(document.getElementById('bm-guests')?.value  || 1);
  const base    = currentBookingGig.price * nights;
  const fee     = +(base * 0.05).toFixed(2);
  const total   = base;
  const providerAmount = +(base - fee).toFixed(2);
  const el_base = document.getElementById('bm-base');
  const el_fee  = document.getElementById('bm-fee');
  const el_tot  = document.getElementById('bm-total');
  const el_provider = document.getElementById('bm-provider');
  if(el_base) el_base.textContent = convertPrice(base);
  if(el_fee)  el_fee.textContent  = convertPrice(fee);
  if(el_tot)  el_tot.textContent  = convertPrice(total);
  if(el_provider) el_provider.textContent = convertPrice(providerAmount);
}
async function confirmBooking(){
  if(!currentBookingGig){ showToast('No gig selected','error'); return; }
  if(!currentUser){ showToast('Please login first to book!','error'); setTimeout(()=>window.location.href='login.html',1500); return; }
  const checkin  = document.getElementById('bm-checkin')?.value;
  const checkout = document.getElementById('bm-checkout')?.value;
  const nights   = parseInt(document.getElementById('bm-nights')?.value  || 1);
  const subtotal = currentBookingGig.price * nights;
  const requestedPrice = discountRequestActive
    ? parseFloat(document.getElementById('bm-discount-offer')?.value || '')
    : null;
  if(discountRequestActive && (!requestedPrice || requestedPrice <= 0 || requestedPrice >= subtotal)){
    showToast('Your proposed total must be below the listed price and greater than zero.','error');
    return;
  }
  const payload  = {
    gig_id:      currentBookingGig.id,
    customer_id: currentUser.id,
    check_in:    checkin,
    check_out:   checkout,
    guests:      parseInt(document.getElementById('bm-guests')?.value || 1),
    duration:    nights,
    total_price: subtotal,
    discount_requested_price: requestedPrice,
    payment_method: 'safepay',
  };
  try {
    const response = await fetch(API + '/api/bookings', {
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify(payload),
    });
    const result = await response.json();
    if(!result.success) throw new Error(result.error || 'Booking request failed');
    const bookings = JSON.parse(localStorage.getItem('RaahiBazar_bookings') || '[]');
    bookings.unshift(result.booking);
    localStorage.setItem('RaahiBazar_bookings', JSON.stringify(bookings));
    showToast(discountRequestActive
      ? 'Discount offer sent to the provider for approval.'
      : 'Booking request sent. The provider must approve it before payment.', 'success');
    closeBookingModal();
    setTimeout(() => { window.location.href = 'my-bookings.html'; }, 1000);
  } catch(e){ showToast(e.message || 'Cannot connect to server. Is Flask running?','error'); }
}
window.addEventListener('click', e => { if(e.target.id === 'bookingModal') closeBookingModal(); });

// ===== CHAT — opens real Messages (user ↔ provider) =====
const chatBtn = document.getElementById('chatBtn');
if (chatBtn) {
  chatBtn.addEventListener('click', () => {
    const u = JSON.parse(localStorage.getItem('raahibazar_user') || 'null');
    if (!u) {
      window.location.href = 'login.html';
      return;
    }

    // Preserve any existing chat routing context so chat opens the correct conversation.
    var params = new URLSearchParams(window.location.search || '');
    var targetUser = params.get('user') || params.get('provider');
    var targetGig = params.get('gig');
    var pageName = (window.location.pathname.split('/').pop() || '').toLowerCase();
    if (!targetGig && pageName === 'gig-detail.html') {
      targetGig = params.get('id');
    }
    var chatUrl = 'chat.html';

    if (targetUser) {
      chatUrl += '?user=' + encodeURIComponent(targetUser);
    } else if (targetGig) {
      chatUrl += '?gig=' + encodeURIComponent(targetGig);
    }

    window.location.href = chatUrl;
  });
}

// ===== SCROLL REVEAL =====
const revealObs = new IntersectionObserver((entries) => {
  entries.forEach(entry => {
    if(entry.isIntersecting){
      entry.target.style.opacity = '1';
      entry.target.style.transform = 'translateY(0)';
      revealObs.unobserve(entry.target);
    }
  });
}, { threshold:0.1, rootMargin:'0px 0px -30px 0px' });

document.querySelectorAll('.service-card, .gig-card, .how-step, .tc').forEach((el, i) => {
  el.style.opacity = '0';
  el.style.transform = 'translateY(22px)';
  el.style.transition = `opacity .6s ${i * 0.07}s ease, transform .6s ${i * 0.07}s ease`;
  revealObs.observe(el);
});

// ===== COUNTER ANIMATION =====
function animateCounter(el){
  const target   = parseFloat(el.dataset.target);
  const suffix   = el.dataset.suffix || '';
  const duration = 1800;
  const start    = performance.now();
  const update   = (now) => {
    const p = Math.min((now - start) / duration, 1);
    const v = 1 - Math.pow(1 - p, 3);
    el.textContent = (target % 1 === 0 ? Math.floor(target * v) : (target * v).toFixed(1)) + suffix;
    if(p < 1) requestAnimationFrame(update);
  };
  requestAnimationFrame(update);
}
const counterObs = new IntersectionObserver(entries => {
  entries.forEach(e => { if(e.isIntersecting){ animateCounter(e.target); counterObs.unobserve(e.target); } });
}, { threshold:0.5 });
document.querySelectorAll('[data-target]').forEach(el => counterObs.observe(el));

// ===== RENDER STARS =====
function renderStars(rating){
  const full = Math.floor(rating);
  return '<span class="star">★</span>'.repeat(full) + '<span class="star-empty">★</span>'.repeat(5 - full);
}

// ===== RENDER GIG CARD =====
function renderGigCard(gig, rank){
  const icon    = CAT_ICONS[gig.category]  || '🌍';
  const color   = CAT_COLORS[gig.category] || '#1b4d7e';
  const flag    = COUNTRY_FLAGS[gig.country] || '🌍';
  const imgUrl = gig.image_url ? (gig.image_url.startsWith('http') ? gig.image_url : API + gig.image_url) : 
                 gig.image ? (gig.image.startsWith('http') ? gig.image : API + gig.image) : 
                 gig.photo_url ? (gig.photo_url.startsWith('http') ? gig.photo_url : API + gig.photo_url) : 
                 (`https://picsum.photos/seed/${encodeURIComponent(gig.id || gig.title || ("gig"+rank))}/640/420`);
  const saved   = isSaved(gig.id) ? 'saved' : '';
  const heart   = isSaved(gig.id) ? '❤️' : '🤍';
  const verified = gig.is_verified ? '<span class="badge badge-green">✓ Verified</span>' : '<span class="badge badge-gold">New</span>';
  const websiteBtn = gig.website_url ? `<a href="${gig.website_url}" target="_blank" class="btn btn-sm btn-outline-peak" onclick="event.stopPropagation()" style="margin-top:6px">🔗 Official Website</a>` : '';

  return `
  <div class="gig-card" onclick="window.location.href='gig-detail.html?id=${gig.id}'">
    <div class="gig-img-placeholder" style="background:linear-gradient(135deg,${color}dd,${color}77);position:relative;overflow:hidden">
      <img src="${imgUrl}" alt="${gig.title || "Gig"}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover" onerror="this.style.display='none'">
      <span>${icon}</span>
      <div class="gig-img-badge">${flag} ${gig.country}</div>
      <div class="gig-img-rank">${rank}</div>
      <button class="save-btn ${saved}" onclick="event.stopPropagation();toggleSave('${gig.id}',this)" title="Save to wishlist">${heart}</button>
    </div>
    <div class="gig-body">
      <div class="gig-meta">
        <span class="gig-category">${(gig.category||'').toUpperCase()}</span>
        <span class="gig-location">📍 ${gig.city}</span>
      </div>
      <div class="gig-name">${gig.title}</div>
      <div class="gig-desc">${(gig.description||'').substring(0,90)}${gig.description?.length>90?'...':''}</div>
      ${websiteBtn}
      <div class="gig-footer">
        <div class="gig-stars">
          ${renderStars(gig.rating||0)}
          <span class="star-count">${gig.rating||0} (${(gig.review_count||0).toLocaleString()})</span>
        </div>
        <div class="gig-price">
          <span class="gp-val" data-price="${gig.price}">${convertPrice(gig.price)}</span>
          <span class="gp-unit">/${(gig.price_unit||'').replace('per ','')}</span>
        </div>
      </div>
      <div style="display:flex;align-items:center;justify-content:space-between;margin-top:12px">
        ${verified}
        <button class="gig-book-btn" style="width:auto;padding:8px 16px" onclick="event.stopPropagation();openBookingModal(${JSON.stringify(gig).replace(/"/g,'&quot;')})">Book Now →</button>
      </div>
    </div>
  </div>`;
}

// ===== LOAD STATS =====
async function loadStats(){
  try {
    const [gr, ur, br] = await Promise.all([
      fetch(`${API}/api/gigs`), fetch(`${API}/api/users`), fetch(`${API}/api/bookings`)
    ]);
    const gd = await gr.json(), ud = await ur.json(), bd = await br.json();
    document.querySelectorAll('[id^="stat-gigs"]').forEach(el => el.textContent = (gd.count||0) + '+');
    document.querySelectorAll('[id^="stat-users"]').forEach(el => el.textContent = (ud.count||0) + '+');
    document.querySelectorAll('[id="s-bookings"]').forEach(el => el.textContent = bd.count||0);
  } catch(e){}
}

// ===== INIT USER NAV =====
function updateUserNav(){
    var user = JSON.parse(localStorage.getItem('raahibazar_user') || 'null');
    if(!user) return;

    // Update UI for logged in user
    var loginBtn = document.getElementById('loginNavBtn');
    if(loginBtn) loginBtn.style.display = 'none';
    
    var joinBtn = document.getElementById('joinFreeBtn');
    if(joinBtn) joinBtn.style.display = 'none';

    var userMenu = document.getElementById('userNavMenu');
    if(userMenu) userMenu.style.display = 'flex';

    var messagesBtn = document.getElementById('messagesNavBtn');
    if(messagesBtn) messagesBtn.style.display = 'inline-flex';

    // Render Avatar
    var navAv = document.getElementById('navAvatar');
    if(navAv){
        var initials = (user.name || 'U').split(' ').map(function(n){return n[0]||'';}).join('').toUpperCase().substring(0,2);
        if(user.avatar_url){
            var fullUrl = user.avatar_url.startsWith('http') ? user.avatar_url : API + user.avatar_url;
            navAv.innerHTML = '<img src="'+fullUrl+'" style="width:100%;height:100%;object-fit:cover;border-radius:50%" onerror="this.parentElement.textContent=\''+initials+'\';this.style.display=\'none\'">';
            navAv.style.background = 'none';
        } else {
            navAv.textContent = initials;
        }
    }

    // Check unread count
    var badge = document.getElementById('unreadBadge');
    if(badge){
        function checkUnread(){
            fetch(API + '/api/chat/unread/' + user.id)
            .then(function(r){ return r.json(); })
            .then(function(d){
                var count = d.unread || 0;
                if(count > 0){
                    badge.style.display = 'inline-flex';
                    badge.textContent   = count > 9 ? '9+' : count;
                } else {
                    badge.style.display = 'none';
                }
            }).catch(function(){});
        }
        checkUnread();
        setInterval(checkUnread, 30000);
    }
}
window.addEventListener('DOMContentLoaded', () => { updateUserNav(); loadStats(); });

var selectedCurrency = 'PKR';
function getCurrencySymbol(){ return 'Rs '; }
function formatPrice(amount){
    var numericAmount = Number(amount || 0);
    return {
        symbol: 'Rs ',
        amount: numericAmount,
        formatted: 'Rs ' + numericAmount.toLocaleString('en-PK'),
        code: 'PKR',
        name: 'Pakistani Rupee',
        flag: '🇵🇰'
    };
}
function buildCurrencySelector(){
    return '<span class="currency-fixed" aria-label="Currency: Pakistani Rupee">🇵🇰 PKR</span>';
}

// ===== LEAFLET SAFETY PATCH =====
// Prevents Invalid LatLng error across all pages
if(typeof L !== 'undefined'){
    var _origMarker = L.marker.bind(L);
    L.marker = function(latlng, options){
        if(!latlng || isNaN(latlng[0]) || isNaN(latlng[1])){
            latlng = [30, 65];
        }
        return _origMarker(latlng, options);
    };
}
