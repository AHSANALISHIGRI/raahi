/**
 * RaahiBazar — Safepay checkout helpers
 */
(function (global) {
  var BACKEND = (typeof global.BACKEND==='string'?global.BACKEND:(typeof window.BACKEND==='string'?window.BACKEND:((location.protocol==='file:'||/^550\d$/.test(location.port))?'http://localhost:5000':'')));

  function frontendBase() {
    if (!window.location.origin || !window.location.origin.startsWith('http')) {
      return '';
    }
    var path = window.location.pathname || '';
    var dir = path.substring(0, path.lastIndexOf('/') + 1);
    return window.location.origin + dir;
  }

  async function startSafepayCheckout(bookingId) {
    var res;
    try {
      res = await fetch(BACKEND + '/api/payments/checkout', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          booking_id: bookingId,
          currency: 'PKR',
          frontend_url: frontendBase(),
        }),
      });
    } catch (err) {
      throw new Error(
        'Cannot reach payment server at ' +
          (BACKEND || window.location.origin) +
          '. Start Flask (python app.py) and try again.'
      );
    }

    var data;
    try {
      data = await res.json();
    } catch (parseErr) {
      throw new Error(
        'Payment server error (HTTP ' + res.status + '). Is Flask running?'
      );
    }
    if (!data.success) {
      var msg = data.error || 'Could not start Safepay checkout';
      if (data.hint) msg += ' — ' + data.hint;
      throw new Error(msg);
    }
    if (!data.checkout_url) {
      throw new Error('No checkout URL returned from server');
    }
    return data;
  }

  async function continuePayment(bookingId) {
    var checkout = await startSafepayCheckout(bookingId);
    sessionStorage.setItem(
      'pending_booking',
      JSON.stringify({ booking_id: bookingId })
    );
    redirectToCheckout(checkout.checkout_url);
    return checkout;
  }

  function redirectToCheckout(checkoutUrl) {
    window.location.href = checkoutUrl;
  }

  global.RaahiPayments = {
    startSafepayCheckout: startSafepayCheckout,
    continuePayment: continuePayment,
    frontendBase: frontendBase,
  };
})(window);
