(function () {
  const scriptUrl = document.currentScript && document.currentScript.src;
  const appRoot = scriptUrl ? new URL("../", scriptUrl) : new URL("./", window.location.href);
  const links = [
    ["Browse Gigs", "gigs.html"],
    ["Messages", "chat.html"],
    ["Schedule Trip", "scheduler.html"],
    ["Group Travel", "group-trip.html"],
    ["Tickets", "tickets.html"],
    ["Map", "map.html"],
  ];
  const sharedPaths = new Set([
    "index.html",
    "gigs.html",
    "chat.html",
    "scheduler.html",
    "group-trip.html",
    "tickets.html",
    "map.html",
    "login.html",
    "register.html",
  ]);
  const pageName = window.location.pathname.split("/").pop() || "index.html";
  const isDashboard = pageName === "dashboard.html";
  const isTickets = pageName === "tickets.html";

  const styles = document.createElement("style");
  styles.textContent = `
    nav.site-shared-nav{position:fixed;top:0;left:0;right:0;z-index:1100;height:64px;display:flex;align-items:center;justify-content:space-between;gap:12px;padding:0 48px;background:rgba(255,255,255,.97);backdrop-filter:blur(20px);border-bottom:1px solid rgba(15,13,11,.08);font-family:'Outfit',Arial,sans-serif;transition:box-shadow .3s}
    nav.site-shared-nav.scrolled{box-shadow:0 2px 20px rgba(15,13,11,.1)}
    .site-shared-nav .nav-logo{flex-shrink:0;display:flex;align-items:center;gap:8px;color:#1b4d7e;text-decoration:none;font:700 24px 'Cormorant Garamond',Georgia,serif;white-space:nowrap}
    .site-shared-nav .nav-logo span{color:#c8882a}
    .site-shared-nav .nav-logo-dot{width:8px;height:8px;border-radius:50%;background:#c8882a}
    .site-shared-nav .nav-links{display:flex;align-items:center;gap:6px;list-style:none;min-width:0;margin:0;padding:0}
    .site-shared-nav .nav-link{display:block;padding:7px 12px;border-radius:8px;color:#6b5f55;text-decoration:none;font:400 13.5px 'Outfit',Arial,sans-serif;white-space:nowrap;transition:all .2s}
    .site-shared-nav .nav-link:hover,.site-shared-nav .nav-link.active{color:#0f0d0b;background:#f4f1ec}
    .site-shared-nav .nav-right{display:flex;align-items:center;gap:8px;flex-shrink:0}
    .site-shared-nav #navCurrencySelector{font-size:12px;color:#6b5f55;white-space:nowrap}
    .site-shared-nav .currency-fixed{font-size:12px;color:#6b5f55;white-space:nowrap}
    .site-shared-nav .btn-ghost,.site-shared-nav .btn-gold{display:inline-flex;align-items:center;justify-content:center;padding:8px 16px;border:1px solid rgba(15,13,11,.14);border-radius:9px;font:500 13.5px 'Outfit',Arial,sans-serif;text-decoration:none;white-space:nowrap;cursor:pointer}
    .site-shared-nav .btn-ghost{background:transparent;color:#2e2720}
    .site-shared-nav .btn-gold{background:#c8882a;border-color:#c8882a;color:#fff}
    .site-shared-nav .btn-ghost:hover{border-color:#1b4d7e;color:#1b4d7e}
    .site-shared-nav .btn-gold:hover{background:#b07220}
    .site-shared-nav #messagesNavBtn{position:relative;width:36px;height:36px;border-radius:50%;background:rgba(27,77,126,.1);border:1px solid rgba(27,77,126,.2);align-items:center;justify-content:center;font-size:18px;text-decoration:none}
    .site-shared-nav #unreadBadge{position:absolute;top:-4px;right:-4px;min-width:18px;height:18px;border-radius:9px;background:#a03c32;color:#fff;font:700 10px 'Outfit',Arial,sans-serif;align-items:center;justify-content:center;border:2px solid #fff;padding:0 3px}
    .site-shared-nav #userNavMenu{display:none;align-items:center;gap:8px}
    .site-shared-nav #navAvatar{width:36px;height:36px;border-radius:50%;background:linear-gradient(135deg,#1b4d7e,#2462a0);display:flex;align-items:center;justify-content:center;font:700 13px 'Cormorant Garamond',Georgia,serif;color:#fff;text-decoration:none;overflow:hidden}
    .site-page-tools{display:flex;align-items:center;gap:8px;min-width:0}
    .site-page-tools:empty{display:none}
    .site-page-tools>a{display:inline-flex;align-items:center;justify-content:center;padding:7px 11px;border:1px solid rgba(15,13,11,.14);border-radius:8px;background:#fff;color:#2e2720;text-decoration:none;font:500 12.5px 'Outfit',Arial,sans-serif;white-space:nowrap}
    .site-page-tools>button{font-family:'Outfit',Arial,sans-serif}
    .site-shared-nav .nav-center{display:flex;align-items:center;gap:12px}
    .site-mobile-toggle{display:none;align-items:center;justify-content:center;width:38px;height:36px;border:1px solid rgba(15,13,11,.14);border-radius:8px;background:#fff;color:#2e2720;font-size:20px;cursor:pointer}
    .site-mobile-menu{position:fixed;top:64px;left:0;right:0;z-index:1099;display:none;flex-direction:column;gap:4px;max-height:calc(100vh - 64px);overflow-y:auto;padding:12px 16px 20px;background:rgba(255,255,255,.98);border-bottom:1px solid rgba(15,13,11,.08);box-shadow:0 10px 24px rgba(15,13,11,.12);font-family:'Outfit',Arial,sans-serif}
    .site-mobile-menu.open{display:flex}
    .site-mobile-menu .nav-link{display:block;padding:11px 12px;border-radius:8px;color:#2e2720;text-decoration:none;font-size:14px}
    .site-mobile-menu .nav-link:hover,.site-mobile-menu .nav-link.active{background:#f4f1ec;color:#1b4d7e}
    .site-mobile-menu .site-page-tools{display:flex;flex-wrap:wrap;margin-top:8px;padding-top:10px;border-top:1px solid rgba(15,13,11,.08)}
    @media(max-width:1100px){
      nav.site-shared-nav{padding:0 24px;gap:8px}
      .site-shared-nav .nav-links{gap:2px}
      .site-shared-nav .nav-link{padding:7px 8px;font-size:12.5px}
      .site-shared-nav .btn-ghost,.site-shared-nav .btn-gold{padding:7px 11px;font-size:12.5px}
      .site-page-tools{gap:5px}
    }
    @media(max-width:820px){
      nav.site-shared-nav{height:64px;padding:0 20px}
      .site-shared-nav>.nav-links{display:none}
      .site-mobile-toggle{display:inline-flex}
      .site-shared-nav>.site-page-tools{display:none}
    }
    @media(max-width:480px){
      nav.site-shared-nav{padding:0 12px;gap:6px}
      .site-shared-nav .nav-logo{font-size:21px}
      .site-shared-nav #navCurrencySelector{display:none}
      .site-shared-nav .btn-ghost,.site-shared-nav .btn-gold{padding:6px 9px;font-size:12px}
      .site-shared-nav .nav-right{gap:5px}
    }
  `;
  document.head.appendChild(styles);

  const oldNav = document.querySelector("body > nav") || document.querySelector("nav");
  const pageTools = document.createElement("div");
  pageTools.className = "site-page-tools";
  const preservedControls = [];
  const preservedControlElements = new Set();
  const preservedPaths = new Set();
  const navCurrency = document.getElementById("navCurrencySelector");
  const messagesButton = document.getElementById("messagesNavBtn");
  const loginButton = document.getElementById(isDashboard ? "navLoginBtn" : "loginNavBtn");
  const joinButton = document.getElementById(isTickets ? "joinNavBtn" : "joinFreeBtn");
  const userMenu = document.getElementById("userNavMenu");
  let avatar = document.getElementById("navAvatar");

  function isSharedLink(element) {
    if (element.tagName !== "A" || !element.getAttribute("href")) return false;
    try {
      return sharedPaths.has(new URL(element.getAttribute("href"), window.location.href).pathname.split("/").pop());
    } catch (error) {
      return false;
    }
  }

  function preserveControl(control) {
    if (preservedControlElements.has(control)) return;
    if (control.tagName === "A") {
      if (isSharedLink(control)) return;
      try {
        const path = new URL(control.getAttribute("href"), window.location.href).pathname.split("/").pop();
        if (preservedPaths.has(path)) return;
        preservedPaths.add(path);
      } catch (error) {
        return;
      }
    }
    preservedControlElements.add(control);
    preservedControls.push(control);
  }

  if (oldNav) {
    Array.from(oldNav.children).forEach(function (child) {
      if (child.matches(".nav-right, .nav-actions")) {
        Array.from(child.children).forEach(function (control) {
          if (
            control === navCurrency ||
            control === messagesButton ||
            control === loginButton ||
            control === joinButton ||
            control === userMenu ||
            control.id === "navToggle" ||
            control.classList.contains("nav-toggle") ||
            isSharedLink(control)
          ) return;
          if (control.matches("button, input, select, textarea") || control.matches(".nav-center") || control.querySelector("button, input, select, textarea")) {
            preserveControl(control);
          } else if (control.tagName === "A" && !isSharedLink(control)) {
            preserveControl(control);
          }
        });
      } else if (child.matches(".nav-center")) {
        preserveControl(child);
      } else if (child.matches(".nav-links")) {
        child.querySelectorAll("a").forEach(preserveControl);
      }
    });
  }

  const sharedNav = document.createElement("nav");
  sharedNav.className = "nav site-shared-nav";
  sharedNav.setAttribute("aria-label", "Main navigation");
  if (oldNav && oldNav.id) sharedNav.id = oldNav.id;

  const brand = document.createElement("a");
  brand.className = "nav-logo";
  brand.href = new URL("index.html", appRoot).href;
  brand.innerHTML = 'Raahi<span>Bazar</span><span class="nav-logo-dot" aria-hidden="true"></span>';
  sharedNav.appendChild(brand);

  const desktopLinks = document.createElement("div");
  desktopLinks.className = "nav-links";
  links.forEach(function (item) {
    const link = document.createElement("a");
    link.className = "nav-link";
    link.href = new URL(item[1], appRoot).href;
    link.textContent = item[0];
    if (item[1] === pageName) link.classList.add("active");
    desktopLinks.appendChild(link);
  });
  sharedNav.appendChild(desktopLinks);

  preservedControls.forEach(function (control) {
    pageTools.appendChild(control);
  });
  sharedNav.appendChild(pageTools);

  const navRight = document.createElement("div");
  navRight.className = "nav-right";

  const currencySelector = navCurrency || document.createElement("div");
  currencySelector.id = "navCurrencySelector";
  if (!currencySelector.firstChild) {
    const currency = document.createElement("span");
    currency.className = "currency-fixed";
    currency.setAttribute("aria-label", "Currency: Pakistani Rupee");
    currency.textContent = "🇵🇰 PKR";
    currencySelector.appendChild(currency);
  }
  navRight.appendChild(currencySelector);

  const chatLink = messagesButton || document.createElement("a");
  chatLink.href = new URL("chat.html", appRoot).href;
  chatLink.id = "messagesNavBtn";
  chatLink.title = "Messages";
  chatLink.setAttribute("aria-label", "Messages");
  chatLink.innerHTML = '<span aria-hidden="true">💬</span><span id="unreadBadge" style="display:none">0</span>';
  navRight.appendChild(chatLink);

  const signInLink = loginButton || document.createElement("a");
  signInLink.href = new URL("login.html", appRoot).href;
  signInLink.id = isDashboard ? "navLoginBtn" : "loginNavBtn";
  signInLink.className = "btn-ghost";
  signInLink.textContent = "Log In";
  navRight.appendChild(signInLink);

  const accountMenu = userMenu || document.createElement("div");
  accountMenu.id = "userNavMenu";
  if (!avatar) {
    avatar = document.createElement("a");
    avatar.id = "navAvatar";
    avatar.href = new URL("dashboard.html", appRoot).href;
    avatar.textContent = "U";
  }
  if (!accountMenu.contains(avatar)) accountMenu.appendChild(avatar);
  navRight.appendChild(accountMenu);

  const createAccountLink = joinButton || document.createElement("a");
  createAccountLink.href = new URL("register.html", appRoot).href;
  createAccountLink.id = isTickets ? "joinNavBtn" : "joinFreeBtn";
  createAccountLink.className = "btn-gold";
  createAccountLink.textContent = "Join Free";
  navRight.appendChild(createAccountLink);

  sharedNav.appendChild(navRight);

  const mobileToggle = document.createElement("button");
  mobileToggle.type = "button";
  mobileToggle.className = "site-mobile-toggle";
  mobileToggle.setAttribute("aria-label", "Open navigation menu");
  mobileToggle.setAttribute("aria-expanded", "false");
  mobileToggle.textContent = "☰";
  sharedNav.insertBefore(mobileToggle, pageTools);

  if (oldNav) oldNav.replaceWith(sharedNav);
  else {
    const previousPadding = window.getComputedStyle(document.body).paddingTop;
    document.body.style.paddingTop = "calc(" + previousPadding + " + 64px)";
    document.body.insertBefore(sharedNav, document.body.firstChild);
  }

  document.querySelectorAll(".mobile-menu").forEach(function (menu) {
    menu.remove();
  });

  const mobileMenu = document.createElement("nav");
  mobileMenu.className = "site-mobile-menu";
  mobileMenu.setAttribute("aria-label", "Main navigation");
  mobileMenu.hidden = true;
  links.forEach(function (item) {
    const link = document.createElement("a");
    link.className = "nav-link";
    link.href = new URL(item[1], appRoot).href;
    link.textContent = item[0];
    if (item[1] === pageName) link.classList.add("active");
    mobileMenu.appendChild(link);
  });
  document.body.appendChild(mobileMenu);

  function placePageTools() {
    if (!pageTools.childElementCount) return;
    if (window.matchMedia("(max-width: 820px)").matches) {
      mobileMenu.appendChild(pageTools);
    } else {
      sharedNav.insertBefore(pageTools, navRight);
    }
  }
  placePageTools();

  function closeMobileMenu() {
    mobileMenu.classList.remove("open");
    mobileMenu.hidden = true;
    mobileToggle.setAttribute("aria-expanded", "false");
  }

  mobileToggle.addEventListener("click", function () {
    const open = mobileMenu.hidden;
    mobileMenu.hidden = !open;
    mobileMenu.classList.toggle("open", open);
    mobileToggle.setAttribute("aria-expanded", String(open));
  });
  mobileMenu.addEventListener("click", function (event) {
    if (event.target.closest("a")) closeMobileMenu();
  });
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") closeMobileMenu();
  });
  window.addEventListener("resize", placePageTools);

  const user = (function () {
    try {
      return JSON.parse(localStorage.getItem("raahibazar_user") || "null");
    } catch (error) {
      return null;
    }
  })();
  if (user) {
    if (isDashboard) {
      signInLink.style.display = "";
      signInLink.textContent = "Log Out";
      signInLink.href = "#";
    } else {
      signInLink.style.display = "none";
    }
    createAccountLink.style.display = "none";
    accountMenu.style.display = "flex";
    chatLink.style.display = "inline-flex";
    const initials = (user.name || "U").split(" ").map(function (part) {
      return part[0] || "";
    }).join("").toUpperCase().substring(0, 2);
    avatar.textContent = initials || "U";
    if (user.avatar_url) {
      const avatarUrl = user.avatar_url.startsWith("http") ? user.avatar_url : (window.BACKEND || "") + user.avatar_url;
      avatar.innerHTML = "";
      const image = document.createElement("img");
      image.src = avatarUrl;
      image.alt = "";
      image.style.cssText = "width:100%;height:100%;object-fit:cover;border-radius:50%";
      image.addEventListener("error", function () {
        image.remove();
        avatar.textContent = initials || "U";
      });
      avatar.appendChild(image);
    }
  } else {
    accountMenu.style.display = "none";
    chatLink.style.display = "none";
    signInLink.style.display = "";
    createAccountLink.style.display = "";
  }

  window.addEventListener("scroll", function () {
    sharedNav.classList.toggle("scrolled", window.scrollY > 20);
  });
})();
