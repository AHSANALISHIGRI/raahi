
// ===== TRUST & VERIFICATION SYSTEM =====
var BACKEND = ((location.protocol==='file:'||/^550\d$/.test(location.port))?'http://localhost:5000':'');

// ===== PHONE VERIFICATION =====
async function sendOTP(phone){
    var user = JSON.parse(localStorage.getItem('raahibazar_user')||'null');
    if(!user) return toast('Please log in first','t-error');
    var res  = await fetch(BACKEND+'/api/trust/otp/send',{
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body: JSON.stringify({user_id:user.id, phone})
    });
    var data = await res.json();
    if(data.success){
        toast('OTP sent to '+phone,'t-info');
        // Show OTP input
        showOTPInput(user.id, 'phone');
    } else {
        toast(data.error,'t-error');
    }
}

async function verifyOTP(userId, otp, type){
    var res  = await fetch(BACKEND+'/api/trust/otp/verify',{
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body: JSON.stringify({user_id:userId, otp, type})
    });
    var data = await res.json();
    if(data.success){
        toast('Verified successfully!','t-info');
        // Update local user
        var user = JSON.parse(localStorage.getItem('raahibazar_user')||'null');
        if(user){ user.phone_verified=true; localStorage.setItem('raahibazar_user',JSON.stringify(user)); }
        return true;
    } else {
        toast(data.error,'t-error');
        return false;
    }
}

function showOTPInput(userId, type){
    var overlay = document.createElement('div');
    overlay.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:9999;display:flex;align-items:center;justify-content:center';
    overlay.innerHTML = '<div style="background:#fff;border-radius:14px;padding:28px;max-width:380px;width:100%;text-align:center">'
        +'<div style="font-size:40px;margin-bottom:12px">📱</div>'
        +'<div style="font-family:Cormorant Garamond,serif;font-size:22px;font-weight:700;color:#0f0d0b;margin-bottom:8px">Enter OTP</div>'
        +'<div style="font-size:14px;color:#6b5f55;margin-bottom:20px">Enter the 6-digit code sent to your phone</div>'
        +'<input id="otpInput" type="text" maxlength="6" placeholder="000000" style="width:100%;padding:14px;text-align:center;font-size:24px;letter-spacing:8px;border:1.5px solid rgba(15,13,11,.12);border-radius:9px;font-family:Outfit,sans-serif;outline:none;margin-bottom:14px">'
        +'<button onclick="verifyOTPFromModal(\''+userId+'\',\''+type+'\')" style="width:100%;padding:12px;background:#1b4d7e;color:#fff;border:none;border-radius:9px;font-size:14px;font-weight:600;cursor:pointer;font-family:Outfit,sans-serif">Verify</button>'
        +'<button onclick="this.closest(\'div[style*=fixed]\').remove()" style="width:100%;padding:10px;background:transparent;border:none;color:#6b5f55;cursor:pointer;font-size:13.5px;margin-top:8px">Cancel</button>'
        +'</div>';
    document.body.appendChild(overlay);
}

async function verifyOTPFromModal(userId, type){
    var otp = document.getElementById('otpInput')?.value.trim();
    if(!otp || otp.length !== 6){ toast('Enter 6-digit OTP','t-error'); return; }
    var ok = await verifyOTP(userId, otp, type);
    if(ok) document.querySelector('div[style*="position:fixed"][style*="z-index:9999"]')?.remove();
}

// ===== BOOKING WITH TRUST CHECKS =====
async function safeCreateBooking(gigId, amount, bookingDate, guests){
    var user = JSON.parse(localStorage.getItem('raahibazar_user')||'null');
    if(!user){ toast('Please log in to book','t-error'); location.href='login.html'; return null; }

    // Check trust status
    var trustRes  = await fetch(BACKEND+'/api/trust/user/'+user.id+'/trust');
    var trustData = await trustRes.json();

    if(trustData.is_blocked){
        toast('Your account is blocked. Contact support.','t-error');
        return null;
    }

    if(!trustData.verified?.phone && !trustData.verified?.email){
        toast('Please verify your phone or email before booking','t-error');
        showVerificationPrompt(user.id);
        return null;
    }

    // Create booking
    var res = await fetch(BACKEND+'/api/trust/booking/create',{
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body: JSON.stringify({customer_id:user.id, gig_id:gigId, amount, booking_date:bookingDate, guests})
    });
    var data = await res.json();
    if(data.success){
        return data;
    } else {
        toast(data.error,'t-error');
        return null;
    }
}

function showVerificationPrompt(userId){
    var phone = prompt('Enter your phone number to receive verification OTP:');
    if(phone) sendOTP(phone);
}

// ===== CANCELLATION CALCULATOR =====
async function showCancellationPolicy(bookingId, bookingDate, amount){
    var hoursUntil = (new Date(bookingDate) - new Date()) / 3600000;
    var pct, reason;
    if(hoursUntil >= 48){ pct=100; reason='Full refund — 48+ hours before'; }
    else if(hoursUntil >= 24){ pct=80; reason='80% refund — 24-48 hours before'; }
    else { pct=50; reason='50% refund — less than 24 hours'; }

    var refund = (amount * pct / 100).toFixed(2);
    if(confirm('Cancellation policy:\n\n'+reason+'\n\nRefund: Rs '+refund+'\n\nCancel this booking?')){
        var res  = await fetch(BACKEND+'/api/trust/booking/'+bookingId+'/cancel',{
            method:'POST',
            headers:{'Content-Type':'application/json'},
            body: JSON.stringify({cancelled_by:'customer', reason:'Customer requested cancellation'})
        });
        var data = await res.json();
        if(data.success){
            toast('Booking cancelled. Refund of Rs '+data.refund.refund_amount+' will be processed.','t-info');
            setTimeout(function(){ location.reload(); }, 2000);
        }
    }
}

// ===== RESCHEDULE BOOKING =====
async function rescheduleBooking(bookingId){
    var newDate = prompt('Enter new date (YYYY-MM-DD):');
    if(!newDate) return;
    var reason  = prompt('Reason for reschedule (optional):') || '';
    var user    = JSON.parse(localStorage.getItem('raahibazar_user')||'null');
    var res     = await fetch(BACKEND+'/api/trust/booking/'+bookingId+'/reschedule',{
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body: JSON.stringify({new_date:newDate, reason, user_id:user?.id})
    });
    var data = await res.json();
    toast(data.success ? 'Booking rescheduled to '+newDate : data.error, data.success?'t-info':'t-error');
    if(data.success) setTimeout(function(){ location.reload(); },1500);
}

// ===== MARK NO-SHOW (provider) =====
async function markNoShow(bookingId){
    var user = JSON.parse(localStorage.getItem('raahibazar_user')||'null');
    if(!confirm('Mark this customer as no-show? Payment will be released to you.')) return;
    var res  = await fetch(BACKEND+'/api/trust/booking/'+bookingId+'/no-show',{
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body: JSON.stringify({provider_id:user?.id})
    });
    var data = await res.json();
    toast(data.success ? 'No-show marked. Payment released.' : data.error, data.success?'t-info':'t-error');
    if(data.success) setTimeout(function(){ location.reload(); },1500);
}

// ===== MARK COMPLETED (provider) =====
async function markCompleted(bookingId){
    if(!confirm('Mark this booking as completed? Escrow payment will be released to you.')) return;
    var res  = await fetch(BACKEND+'/api/trust/booking/'+bookingId+'/complete',{
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body: JSON.stringify({})
    });
    var data = await res.json();
    toast(data.success ? 'Booking completed! Payment released.' : data.error, data.success?'t-info':'t-error');
    if(data.success) setTimeout(function(){ location.reload(); },1500);
}

// ===== TRUST SCORE BADGE =====
async function loadTrustBadge(userId, containerId){
    var res  = await fetch(BACKEND+'/api/trust/user/'+userId+'/trust');
    var data = await res.json();
    if(!data.success) return;
    var el = document.getElementById(containerId);
    if(!el) return;
    var color = data.trust_score>=150?'#2e6e45':data.trust_score>=100?'#1b4d7e':data.trust_score>=50?'#c8882a':'#a03c32';
    el.innerHTML = '<div style="display:inline-flex;align-items:center;gap:6px;padding:4px 12px;background:'+color+'15;border:1px solid '+color+'30;border-radius:20px;font-size:12.5px">'
        +'<span style="color:'+color+';font-weight:600">'+data.trust_level+'</span>'
        +'<span style="color:#6b5f55">'+data.trust_score+' pts</span>'
        +(data.strike_count>0?'<span style="color:#a03c32">⚠️ '+data.strike_count+' strikes</span>':'')
        +(data.verified?.phone?'<span title="Phone verified">📱✓</span>':'')
        +(data.verified?.cnic?'<span title="CNIC verified">🪪✓</span>':'')
        +'</div>';
}

// ===== FRAUD DETECTION IN CHAT =====
async function checkMessageFraud(message, userId){
    var res  = await fetch(BACKEND+'/api/trust/chat/check',{
        method:'POST',
        headers:{'Content-Type':'application/json'},
        body: JSON.stringify({message, user_id:userId})
    });
    var data = await res.json();
    return data;
}

// Hook into chat send
var _origSendMessage = typeof sendMessage === 'function' ? sendMessage : null;
if(_origSendMessage){
    window.sendMessage = async function(){
        var input   = document.getElementById('msgInput');
        var message = input?.value?.trim();
        var user    = JSON.parse(localStorage.getItem('raahibazar_user')||'null');
        if(!message || !user) return _origSendMessage();
        var fraud = await checkMessageFraud(message, user.id);
        if(fraud.is_fraud && fraud.warning){
            // Show warning banner
            var warn = document.createElement('div');
            warn.style.cssText = 'background:#fff3cd;border:.5px solid #ffc107;border-radius:8px;padding:10px 14px;font-size:13px;color:#856404;margin:8px 20px;display:flex;gap:8px;align-items:center';
            warn.innerHTML = fraud.warning + '<button onclick="this.parentElement.remove()" style="margin-left:auto;background:none;border:none;cursor:pointer;font-size:16px">×</button>';
            document.getElementById('messagesArea')?.appendChild(warn);
            input.value = '';
            return;
        }
        _origSendMessage();
    };
}

// Toast helper
function toast(msg, type){
    var tw = document.getElementById('toastWrap');
    if(!tw) return;
    var t = document.createElement('div');
    t.className = 'toast ' + (type||'t-info');
    t.textContent = msg;
    tw.appendChild(t);
    setTimeout(function(){ t.remove(); }, 3500);
}
