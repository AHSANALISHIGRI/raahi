(function () {
  const nativeFetch = window.fetch.bind(window);
  const localBackendOrigins = new Set([
    'http://localhost:5000',
    'http://127.0.0.1:5000',
  ]);

  window.fetch = function (input, init) {
    let url;
    try {
      url = new URL(typeof input === 'string' ? input : input.url, window.location.href);
    } catch (error) {
      return nativeFetch(input, init);
    }

    let configuredOrigin = '';
    if (typeof window.BACKEND === 'string' && window.BACKEND) {
      try {
        configuredOrigin = new URL(window.BACKEND, window.location.href).origin;
      } catch (error) {
        configuredOrigin = '';
      }
    }

    const isApiRequest = url.pathname.startsWith('/api/')
      && (url.origin === window.location.origin
        || localBackendOrigins.has(url.origin)
        || url.origin === configuredOrigin);
    if (!isApiRequest) return nativeFetch(input, init);

    let requestInput = input;
    if (localBackendOrigins.has(url.origin)
      && (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1')
      && url.hostname !== window.location.hostname) {
      const sameSiteUrl = new URL(url.href);
      sameSiteUrl.hostname = window.location.hostname;
      requestInput = typeof Request !== 'undefined' && input instanceof Request
        ? new Request(sameSiteUrl.href, input)
        : sameSiteUrl.href;
    }

    return nativeFetch(requestInput, Object.assign({}, init || {}, { credentials: 'include' }));
  };

  window.RaahiAuth = {
    async logout() {
      const backend = typeof window.BACKEND === 'string'
        ? window.BACKEND
        : ((window.location.protocol === 'file:' || /^550\d$/.test(window.location.port))
          ? 'http://localhost:5000'
          : '');
      const response = await window.fetch(backend + '/api/auth/logout', { method: 'POST' });
      if (!response.ok && response.status !== 401) {
        throw new Error('The server could not end this session.');
      }
      window.localStorage.removeItem('raahibazar_user');
      window.location.href = 'index.html';
    },
  };
})();
