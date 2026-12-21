
function getGigImageUrl(g){
    if(!g.image_url) return null;
    if(g.image_url.startsWith('http')) return g.image_url;
    return ((typeof window.BACKEND==='string'?window.BACKEND:((location.protocol==='file:'||/^550\d$/.test(location.port))?'http://localhost:5000':''))) + g.image_url;
}

function getGigSymbol(){
    return 'Rs ';
}
function getGigPriceStr(g){
    return getGigSymbol(g) + g.price;
}
function getViewerSymbol(){
    return 'Rs ';
}
var B = (typeof window.BACKEND==='string'?window.BACKEND:((location.protocol==='file:'||/^550\d$/.test(location.port))?'http://localhost:5000':''));
var allG=[],filt=[],pg=1,PP=6;
var searchTimer=null,searchRequestId=0;
var CL={hotel:'#1b4d7e',guide:'#c8882a',transport:'#2e6e45',homestay:'#a03c32',worker:'#be8c14',food:'#6040a0',other:'#888'};
var LB={hotel:'Hotel',guide:'Guide',transport:'Transport',homestay:'HomeStay',worker:'Worker',food:'Food',other:'Other'};

function loadGigs(query){
    var requestId=++searchRequestId;
    var q=(query||'').trim();
    var url=B+'/api/gigs'+(q?'?q='+encodeURIComponent(q):'');
    var list=document.getElementById('gigsList');
    if(list)list.innerHTML='<div style="grid-column:1/-1;text-align:center;padding:40px;color:#6b5f55">Loading gigs...</div>';
    fetch(url)
    .then(function(r){
        if(!r.ok)throw new Error('Gig search request failed: '+r.status);
        return r.json();
    })
    .then(function(d){
        if(requestId!==searchRequestId)return;
        if(d.success===false)throw new Error(d.error||'Gig search failed');
        allG=d.gigs||[];
        var sub=document.getElementById('pageSubtitle');
        if(sub)sub.textContent=allG.length+' gigs available';
        applyFilters();
    })
    .catch(function(e){
        if(requestId!==searchRequestId)return;
        console.error('Error:',e);
        if(list)list.innerHTML='<div style="grid-column:1/-1;text-align:center;padding:32px;color:#a03c32">Cannot connect to Flask.</div>';
    });
}

function applyFilters(){
    var q=(document.getElementById('searchInput')||{value:''}).value.toLowerCase().trim();
    var mp=parseFloat((document.getElementById('priceRange')||{value:100000}).value);
    var rEl=document.querySelector('input[name="rating"]:checked');
    var mr=parseFloat(rEl?rEl.value:0);
    var sb=(document.getElementById('sortSelect')||{value:'rating'}).value;
    var vo=(document.getElementById('fverified')||{checked:false}).checked;
    var tabEl=document.querySelector('.stab.active');
    var at=tabEl?(tabEl.dataset.category||''):'';
    var province=(document.getElementById('provinceFilter')||{value:''}).value;
    var city=(document.getElementById('cityFilter')||{value:''}).value.toLowerCase().trim();
    filt=allG.filter(function(g){
        if(at&&g.category!==at)return false;
        if(g.country!=='Pakistan')return false;
        if(province&&g.province!==province)return false;
        if(city&&!(String(g.city||'')+' '+String(g.area||'')).toLowerCase().includes(city))return false;
        if(g.price>mp)return false;
        if((g.rating||0)<mr)return false;
        if(vo&&!g.is_verified)return false;
        return true;
    });
    filt.sort(function(a,b){
        if(q && sb === 'rating'){
            var as = a.search_score || 0;
            var bs = b.search_score || 0;
            if(bs !== as) return bs - as;
        }
        if(sb==='price_asc')return a.price-b.price;
        if(sb==='price_desc')return b.price-a.price;
        if(sb==='reviews')return(b.review_count||0)-(a.review_count||0);
        if(sb==='newest')return new Date(b.created_at)-new Date(a.created_at);
        return(b.rating||0)-(a.rating||0);
    });
    pg=1;
    draw();
}

function makeCard(g,rank){
    var div=document.createElement('div');
    div.className='gig-card';
    div.style.cursor='pointer';
    div.addEventListener('click',function(){ location.href='booking.html?id='+g.id; });
    var cl=CL[g.category]||'#1b4d7e';
    var lb=LB[g.category]||g.category||'Other';
    var stars='';
    for(var s=0;s<5;s++){stars+=s<Math.floor(g.rating||0)?'&#9733;':'&#9734;';}
    var vbadge=g.is_verified?'Verified':'New';
    var vc=g.is_verified?'rgba(46,110,69,.1)':'rgba(200,136,42,.1)';
    var vt=g.is_verified?'#2e6e45':'#c8882a';
    var hasRealImage = !!(g.image_url || g.image || g.photo_url);
    var imgUrl = g.image_url ? (g.image_url.startsWith('http') ? g.image_url : B + g.image_url) : 
                 g.image ? (g.image.startsWith('http') ? g.image : B + g.image) : 
                 g.photo_url ? (g.photo_url.startsWith('http') ? g.photo_url : B + g.photo_url) : 
                 ('https://picsum.photos/seed/' + encodeURIComponent(g.id || g.title || ('gig'+rank)) + '/640/420');
    div.innerHTML=''
        +'<div class="gig-img-placeholder" style="background:linear-gradient(135deg,'+cl+'dd,'+cl+'77);position:relative;display:flex;align-items:center;justify-content:center;min-height:180px;overflow:hidden">'
        +'<img src="'+imgUrl+'" alt="'+(g.title||'Gig')+'" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover" onerror="this.style.display=\'none\'">'
        +(hasRealImage ? '' : '<span style="font-size:28px;font-weight:700;color:rgba(255,255,255,.9);position:relative;z-index:1">'+lb+'</span>')
        +'<div class="gig-img-badge">'+g.country+'</div>'
        +'<div class="gig-img-rank">'+rank+'</div>'
        +'</div>'
        +'<div class="gig-body">'
        +'<div class="gig-meta"><span class="gig-category">'+lb.toUpperCase()+'</span><span class="gig-location"> '+[g.area,g.city,g.province].filter(Boolean).join(', ')+'</span></div>'
        +'<div class="gig-name">'+g.title+'</div>'
        +'<div class="gig-desc">'+(g.description||'').substring(0,90)+'...</div>'
        +(g.website_url?'<div style="font-size:12px;margin:5px 0">Website: '+g.website_url+'</div>':'')
        +'<div class="gig-footer">'
        +'<div><span style="color:#c8882a">'+stars+'</span> <span style="font-size:12px;color:#6b5f55">'+(g.rating||0)+' ('+(g.review_count||0)+')</span></div>'
        +'<div><span class="gp-val">'+getGigPriceStr(g)+'</span><span class="gp-unit"> /'+(g.price_unit||'').replace('per ','')+'</span></div>'
        +'</div>'
        +'<div style="display:flex;justify-content:space-between;align-items:center;margin-top:10px">'
        +'<span style="font-size:11px;padding:2px 8px;background:'+vc+';color:'+vt+';border-radius:8px">'+vbadge+'</span>'
        +'<button class="gig-book-btn" style="width:auto;padding:8px 16px">Book Now</button>' + '<a href="chat.html?gig='+g.id+'" onclick="event.stopPropagation()" style="padding:8px 14px;background:rgba(27,77,126,.1);border:1px solid rgba(27,77,126,.2);color:#1b4d7e;border-radius:7px;font-size:12.5px;font-weight:500;text-decoration:none;display:inline-flex;align-items:center;gap:4px">💬 Chat</a>'
        +'</div>'
        +'</div>';
    var btn=div.querySelector('.gig-book-btn');
    if(btn)btn.addEventListener('click',function(e){e.stopPropagation();location.href='booking.html?id='+g.id;});
    return div;
}

function draw(){
    var list=document.getElementById('gigsList');
    var count=document.getElementById('gigCount');
    if(count)count.textContent=filt.length;
    if(!filt.length){
        if(list)list.innerHTML='<div style="grid-column:1/-1;text-align:center;padding:48px;color:#6b5f55">No gigs found.</div>';
        var p=document.getElementById('pagination');if(p)p.innerHTML='';
        return;
    }
    var start=(pg-1)*PP;
    var page=filt.slice(start,start+PP);
    if(list){
        list.innerHTML='';
        page.forEach(function(g,i){ list.appendChild(makeCard(g,start+i+1)); });
    }
    drawPag();
}

function drawPag(){
    var tot=Math.ceil(filt.length/PP);
    var p=document.getElementById('pagination');
    if(!p||tot<=1){if(p)p.innerHTML='';return;}
    var h='<button class="page-btn" onclick="goPg('+(pg-1)+')" '+(pg===1?'disabled':'')+'>Prev</button>';
    for(var i=1;i<=tot;i++){
        if(i===1||i===tot||Math.abs(i-pg)<=1)h+='<button class="page-btn '+(i===pg?'active':'')+'" onclick="goPg('+i+')">'+i+'</button>';
        else if(Math.abs(i-pg)===2)h+='<span style="padding:0 6px">...</span>';
    }
    h+='<button class="page-btn" onclick="goPg('+(pg+1)+')" '+(pg===tot?'disabled':'')+'>Next</button>';
    p.innerHTML=h;
}

function goPg(n){
    var tot=Math.ceil(filt.length/PP);
    if(n<1||n>tot)return;
    pg=n;draw();
    window.scrollTo({top:300,behavior:'smooth'});
}

function clearFilters(){
    clearTimeout(searchTimer);
    var si=document.getElementById('searchInput');if(si)si.value='';
    var pr=document.getElementById('priceRange');if(pr)pr.value=100000;
    var pv=document.getElementById('priceVal');if(pv)pv.textContent='Rs 100,000';
    var pf=document.getElementById('provinceFilter');if(pf)pf.value='';
    var cf=document.getElementById('cityFilter');if(cf)cf.value='';
    var ra=document.getElementById('rany');if(ra)ra.checked=true;
    var fv=document.getElementById('fverified');if(fv)fv.checked=false;
    document.querySelectorAll('.stab').forEach(function(t){t.classList.toggle('active',t.dataset.category==='');});
    loadGigs('');
}

document.querySelectorAll('.stab').forEach(function(tab){
    tab.addEventListener('click',function(){
        document.querySelectorAll('.stab').forEach(function(t){t.classList.remove('active');});
        this.classList.add('active');
        applyFilters();
    });
});

var ss=document.getElementById('sortSelect');
if(ss)ss.addEventListener('change',applyFilters);
var pr2=document.getElementById('priceRange');
if(pr2)pr2.addEventListener('input',function(){
    var pv=document.getElementById('priceVal');
    if(pv)pv.textContent=(typeof getViewerSymbol==='function'?getViewerSymbol():'Rs ')+this.value;
    applyFilters();
});
['provinceFilter','cityFilter'].forEach(function(id){
    var el=document.getElementById(id);
    if(el)el.addEventListener('input',applyFilters);
    if(el)el.addEventListener('change',applyFilters);
});
document.querySelectorAll('input[name="rating"]').forEach(function(r){r.addEventListener('change',applyFilters);});

var initialParams = new URLSearchParams(window.location.search);
var initialQuery = (initialParams.get('q') || '').trim();
var initialCountry = initialParams.get('country') || '';
var initialCategory = initialParams.get('cat') || '';
var searchInput = document.getElementById('searchInput');
if(searchInput){
    searchInput.value=initialQuery;
    searchInput.addEventListener('input',function(){
        searchRequestId++;
        clearTimeout(searchTimer);
        searchTimer=setTimeout(function(){loadGigs(searchInput.value);},250);
    });
}
if(initialCountry){
    var countryCheckbox=document.querySelector('#countryFilters input[value="'+initialCountry+'"]');
    if(countryCheckbox){
        countryCheckbox.checked=true;
        var allCountries=document.getElementById('ca');
        if(allCountries)allCountries.checked=false;
    }
}
if(initialCategory){
    document.querySelectorAll('.stab').forEach(function(tab){
        tab.classList.toggle('active',tab.dataset.category===initialCategory);
    });
}
loadGigs(initialQuery);
