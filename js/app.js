{
const $=s=>document.querySelector(s);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pad=n=>String(n).padStart(2,'0');
const key=(y,m,d)=>{const t=new Date(y,m,d);return `${t.getFullYear()}-${pad(t.getMonth()+1)}-${pad(t.getDate())}`};
const parse=k=>{const[a,b,c]=k.split('-').map(Number);return new Date(a,b-1,c)};
const addDays=(k,n)=>{const d=parse(k);return key(d.getFullYear(),d.getMonth(),d.getDate()+n)};
const NOW=new Date();const TODAY=key(NOW.getFullYear(),NOW.getMonth(),NOW.getDate());
const money=c=>(c<0?'−':'')+'$'+Math.abs(c/100).toLocaleString('en-US',{maximumFractionDigits:0});
const money2=c=>(c<0?'−':'')+'$'+Math.abs(c/100).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
const MONTHS=['January','February','March','April','May','June','July','August','September','October','November','December'];
const fmtDay=k=>parse(k).toLocaleDateString('en-US',{weekday:'long',month:'long',day:'numeric'});
const shortDay=k=>parse(k).toLocaleDateString('en-US',{weekday:'short',month:'short',day:'numeric'});
const subDay=k=>parse(k).toLocaleDateString('en-US',/^(Today|Tomorrow)$/.test(relDay(k))?{weekday:'long',month:'long',day:'numeric'}:{month:'long',day:'numeric'});
const relDay=k=>{const d=Math.round((parse(k)-parse(TODAY))/864e5);return d===0?'Today':d===1?'Tomorrow':d===-1?'Yesterday':d<0?`${-d} days ago`:d<7?parse(k).toLocaleDateString('en-US',{weekday:'long'}):`In ${d} days`};
const to24=t=>{const m=/(\d+):(\d+)\s*(AM|PM)/i.exec(t||'');if(!m)return '';let h=+m[1]%12;if(/pm/i.test(m[3]))h+=12;return pad(h)+':'+m[2]};
const from24=v=>{if(!v)return '';let[h,mi]=v.split(':').map(Number);const ap=h>=12?'PM':'AM';h=h%12||12;return `${h}:${pad(mi)} ${ap}`};

const TYPES={event:{n:'Event',k:'var(--c1)'},task:{n:'Task',k:'var(--c7)'},errand:{n:'Errand',k:'var(--c2)'},chore:{n:'Chore',k:'var(--c3)'},bill:{n:'Bill due',k:'var(--c8)'}};
const ORDER=Object.keys(TYPES);
const CHECK=['task','errand','chore'];
const RAINBOW=[['Red',0],['Orange',25],['Amber',40],['Yellow',52],['Lime',85],['Green',135],['Teal',170],['Sky',195],['Blue',220],['Indigo',245],['Violet',275],['Pink',320]].map(([n,h])=>({n,c:`hsl(${h} 82% ${h>=40&&h<=90?46:54}%)`}));
const kOf=i=>i.color||TYPES[i.type].k;
const CATS=['Housing','Groceries','Dining','Transport','Utilities','Kids','Fun'];
const CK=['var(--c1)','var(--c2)','var(--c3)','var(--c4)','var(--c5)','var(--c6)','var(--c7)'];
const catColor=c=>CK[CATS.indexOf(c)]||'var(--mute)';
const PEOPLE=['Michael','Jordan','Ava'];
const SEQ=['#cce3fd','#9dc8f7','#6aabf1','#338ced','#2370cd','#1757ac','#0e3d7e'];

let seed=7;const rnd=()=>{seed|=0;seed=seed+0x6D2B79F5|0;let t=Math.imul(seed^seed>>>15,1|seed);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296};
const ri=(a,b)=>Math.round(a+rnd()*(b-a));

let items=[],tx=[],uid=1;
const budgets={Housing:185000,Groceries:90000,Dining:30000,Transport:32000,Utilities:35000,Kids:25000,Fun:20000};
const BILLS=[[1,'Rent','Housing',185000,'Autopay from checking'],[8,'Streaming bundle','Fun',2299,'Card ending 4417'],[12,'Electric bill','Utilities',14200,'Pacific Power, pay online'],[18,'Internet','Utilities',7000,'Autopay'],[22,'Phone plan','Utilities',9500,'Family plan, 3 lines'],[27,'Car insurance','Transport',13200,'Policy renews in March']];
const ONE=[[4,'event','Dentist checkup','3:30 PM','Ava','Bright Smiles Dental, Oak St','Bring the insurance card.'],[6,'errand','Pick up dry cleaning','10:00 AM','Jordan','Main St Cleaners','Two suits and the blue dress.'],[9,'task','Renew car registration','','Michael','Online at the DMV site','Due by the end of the month.'],[11,'event','Date night','7:00 PM','Michael, Jordan','Luca Trattoria','Sitter booked from 6:30.'],[14,'task','Sign school field-trip form','','Jordan','','Return to Ms. Rivera by Friday.'],[16,'task','Schedule furnace service','','Michael','','Call Comfort Air.'],[17,'event','Book club','7:30 PM','Jordan','Maya\'s house','Finish chapters 10 to 14.'],[19,'event','Holiday party at the Parks\'','6:00 PM','Everyone','14 Maple Ct','Bring the dessert tray.'],[20,'errand','Return library books','11:00 AM','Ava','Central Library','Three books, due the 21st.'],[21,'event','Piano lesson','4:00 PM','Ava','Ms. Chen\'s studio','Practise the recital piece.'],[23,'errand','Pharmacy pickup','5:30 PM','Jordan','Corner Pharmacy','Prescription is ready.'],[26,'event','Movie afternoon','2:00 PM','Everyone','Regal Cinemas','Tickets are in Michael\'s email.'],[28,'event','Parent-teacher conference','4:15 PM','Michael, Jordan','Lincoln Elementary, room 12','']];

function gen(y,m){
 const n=new Date(y,m+1,0).getDate();
 const tadd=(d,desc,cat,amt)=>{const k=key(y,m,d);if(k<=TODAY)tx.push({id:uid++,date:k,desc,cat,amt})};
 const iadd=(d,type,title,time,who,where,notes,extra)=>{const k=key(y,m,d);items.push({id:uid++,date:k,type,title,time,who,where,notes,color:null,done:k<TODAY&&type!=='event'&&rnd()>.12,...extra})};
 [1,15].forEach(d=>tadd(d,'Paycheck · Michael','Income',245000));
 [10,25].forEach(d=>tadd(d,'Paycheck · Jordan','Income',172000));
 BILLS.forEach(([d,t,c,a,no])=>{iadd(d,'bill',t,'',c,'',`${money2(a)} · ${no}`,{amt:a,cat:c});tadd(d,t,c,-a)});
 ONE.forEach(o=>iadd(...o));
 for(let d=1;d<=n;d++){
  const w=new Date(y,m,d).getDay(),wk=Math.floor((d-1)/7);
  if(w===2)iadd(d,'chore','Take out trash & recycling','8:00 PM',PEOPLE[(wk+m)%3],'Curb pickup Wednesday morning','Recycling goes in the blue bin.');
  if(w===0)iadd(d,'chore','Laundry','10:00 AM',PEOPLE[(wk+m+1)%3],'','Wash, fold and put away.');
  if(w===6&&wk%2===0)iadd(d,'chore','Clean bathrooms','9:00 AM',PEOPLE[(wk+m+2)%3],'','Both bathrooms; supplies under the sink.');
  if(w===4)iadd(d,'chore','Water plants','6:00 PM','Ava','','Skip the cactus.');
  if(w===5)iadd(d,'chore','Vacuum downstairs','5:00 PM',PEOPLE[(wk+m+1)%3],'','Living room, hall and kitchen.');
  if(w===1)iadd(d,'chore','Load and run dishwasher','8:30 PM',PEOPLE[(wk+m+2)%3],'','Empty it in the morning.');
  if(w===3)iadd(d,'event','Soccer practice','5:30 PM','Ava','Riverside Field 3','Cleats and water bottle.');
  if(w===6&&wk%2===1)iadd(d,'errand','Costco run','10:00 AM','Michael, Jordan','Costco, Hwy 99','Paper towels, coffee, snacks.');
  if(w===6||w===2||(w===4&&rnd()<.5))tadd(d,['Safeway','Trader Joe\'s','Costco','Farmers market'][ri(0,3)],'Groceries',-ri(4200,16800));
  if(rnd()<.24)tadd(d,['Thai Basil','Burrito Barn','Coffee House','Pizza Night','Sushi Go'][ri(0,4)],'Dining',-ri(900,7200));
  if(w===1||(w===5&&rnd()<.4))tadd(d,'Shell gas','Transport',-ri(3800,6200));
  if(rnd()<.09)tadd(d,['School lunch account','Art class','Shoes for Ava','Field trip'][ri(0,3)],'Kids',-ri(1500,9000));
  if(rnd()<.08)tadd(d,['Movie tickets','Bookstore','Mini golf','Concert'][ri(0,3)],'Fun',-ri(1500,6500));
 }
}
for(let o=-2;o<=2;o++){const t=new Date(NOW.getFullYear(),NOW.getMonth()+o,1);gen(t.getFullYear(),t.getMonth())}

let cur=new Date(NOW.getFullYear(),NOW.getMonth(),1),calMode='events';
const ym=()=>`${cur.getFullYear()}-${pad(cur.getMonth()+1)}`;
const inMonth=k=>k.startsWith(ym());
const dayTx=k=>tx.filter(t=>t.date===k);
const tk=i=>to24(i.time)||'99';
const byTime=(a,b)=>(a.date<b.date?-1:a.date>b.date?1:0)||(tk(a)<tk(b)?-1:tk(a)>tk(b)?1:0);
const dayItems=k=>items.filter(i=>i.date===k).sort((a,b)=>ORDER.indexOf(a.type)-ORDER.indexOf(b.type)||byTime(a,b));
const sums=list=>{let i=0,e=0;list.forEach(t=>t.amt>0?i+=t.amt:e-=t.amt);return{i,e}};
const step=(v,mx)=>v<=0?-1:Math.min(6,Math.floor(Math.sqrt(v/mx)*7));
const range=(a,n)=>Array.from({length:n},(_,i)=>addDays(a,i));

/* ---------- calendar ---------- */
function renderCal(){
 const y=cur.getFullYear(),m=cur.getMonth(),heat=calMode==='spend';
 $('#mtitle').textContent=`${MONTHS[m]} ${y}`;
 const s=sums(tx.filter(t=>inMonth(t.date)));
 const up=items.filter(i=>inMonth(i.date)&&i.type==='bill'&&i.date>TODAY).reduce((a,b)=>a+b.amt,0);
 $('#msum').innerHTML=`<div>Income so far<strong class="inc">${money(s.i)}</strong></div><div>Spent so far<strong>${money(s.e)}</strong></div><div>Net<strong>${money(s.i-s.e)}</strong></div><div>Bills still due<strong>${money(up)}</strong></div>`;
 $('#m-events').setAttribute('aria-pressed',!heat);$('#m-spend').setAttribute('aria-pressed',heat);
 const first=new Date(y,m,1).getDay(),n=new Date(y,m+1,0).getDate(),cells=Math.ceil((first+n)/7)*7;
 const keys=Array.from({length:cells},(_,c)=>key(y,m,c-first+1));
 const mx=Math.max(1,...keys.map(k=>sums(dayTx(k)).e));
 $('#legend').innerHTML=heat?`<div class="scale">Less <i style="background:var(--soft)"></i>${SEQ.map(c=>`<i style="background:${c}"></i>`).join('')} More · darkest is ${money(mx)} in a day</div>`:Object.values(TYPES).map(t=>`<span style="--k:${t.k}">${t.n}</span>`).join('');
 $('#calnote').textContent=heat?'Each day is shaded by how much was spent. Click a day to see its transactions and items.':'Click an item to open it, double-click a day to see the whole day, and click an empty part of a day to add something. Sample data for a household of Michael, Jordan and Ava.';
 let h=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].map(d=>`<div class="dow">${d}</div>`).join('');
 for(const k of keys){
  const d=parse(k).getDate(),its=dayItems(k),s=sums(dayTx(k)),out=!inMonth(k);
  if(heat){
   const st=step(s.e,mx),fut=k>TODAY,bg=fut?'var(--panel)':st<0?'var(--soft)':SEQ[st];
   h+=`<div class="day hm ${st>=3&&!fut?'dk':st>=0&&!fut?'lt':''} ${k===TODAY?'today':''}" data-day="${k}" style="background:${bg}${out?';opacity:.5':''}"><button class="dnum" aria-label="${fmtDay(k)}">${d}</button><span class="hv">${fut?'<small>Not yet</small>':`<span class="big">${s.e?money(s.e):'$0'}</span>${s.i?`<small>+${money(s.i)} in</small>`:''}`}</span></div>`;
   continue;
  }
  h+=`<div class="day ${out?'out':''} ${k===TODAY?'today':''}" data-day="${k}"><button class="dnum" aria-label="${fmtDay(k)}, open day">${d}</button><button class="add" data-add="${k}" aria-label="Add to ${fmtDay(k)}">+</button>`+
   its.slice(0,3).map(i=>`<button class="chip${i.done?' done':''}" style="--k:${kOf(i)}" data-item="${i.id}" title="${esc(i.title)}">${esc(i.title)}</button>`).join('')+
   (its.length>3?`<button class="more" data-more="1">+${its.length-3} more</button>`:'')+
   (s.i||s.e?`<button class="money" data-more="1" aria-label="Money for ${fmtDay(k)}"><span class="inc">${s.i?'+'+money(s.i):''}</span><span>${s.e?'−'+money(s.e).replace('−',''):''}</span></button>`:'')+`</div>`;
 }
 $('#grid').innerHTML=h;
}
let clickT=null;
$('#grid').addEventListener('click',e=>{
 const day=e.target.closest('.day');if(!day)return;
 const b=e.target.closest('button'),k=day.dataset.day;
 clearTimeout(clickT);
 if(e.detail>1)return;
 const act=()=>{
  if(calMode==='spend'||(b&&(b.classList.contains('dnum')||b.dataset.more)))openDay(k);
  else if(b&&b.dataset.item)openItem(+b.dataset.item);
  else openForm(null,k);
 };
 if(b&&b.dataset.add)return openForm(null,k);
 if(e.detail===0)return act();
 clickT=setTimeout(act,240);
});
$('#grid').addEventListener('dblclick',e=>{const day=e.target.closest('.day');if(!day)return;clearTimeout(clickT);getSelection().removeAllRanges();openDay(day.dataset.day)});
$('#m-events').onclick=()=>{calMode='events';renderCal()};
$('#m-spend').onclick=()=>{calMode='spend';renderCal()};
const shift=n=>{cur=new Date(cur.getFullYear(),cur.getMonth()+n,1);render()};
$('#prev').onclick=()=>shift(-1);$('#next').onclick=()=>shift(1);$('#bprev').onclick=()=>shift(-1);$('#bnext').onclick=()=>shift(1);
$('#tod').onclick=()=>{cur=new Date(NOW.getFullYear(),NOW.getMonth(),1);render()};

/* ---------- modals ---------- */
const ov=$('#ov'),modal=$('#modal');let lastFocus=null;
function openModal(html){if(!ov.classList.contains('on'))lastFocus=document.activeElement;modal.innerHTML=html+`<div class="row" id="mact"></div>`;ov.classList.add('on');modal.scrollTop=0;const f=modal.querySelector('input:not([type=checkbox]),button');f&&f.focus()}
function closeModal(){ov.classList.remove('on');stopUpload();lastFocus&&lastFocus.focus&&lastFocus.focus()}
ov.addEventListener('mousedown',e=>{if(e.target===ov)closeModal()});
document.addEventListener('keydown',e=>{if(e.key==='Escape'){if(ov.classList.contains('on'))closeModal();else $('#panel').classList.remove('on')}});
function setDone(id,v){const it=items.find(i=>i.id===id);if(!it)return;it.done=v;render();toast({type:it.type,title:v?`${it.title}: done`:`${it.title}: not done`,body:'The calendar is updated.'});return it}
modal.addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;
 if(b.dataset.close!==undefined)closeModal();
 else if(b.dataset.item)openItem(+b.dataset.item);
 else if(b.dataset.day)openDay(b.dataset.day);
 else if(b.dataset.toggle){const it=items.find(i=>i.id==b.dataset.toggle);setDone(it.id,!it.done);openItem(it.id)}
 else if(b.dataset.edit)openForm(items.find(i=>i.id==b.dataset.edit));
 else if(b.dataset.add)openForm(null,b.dataset.add);
 else if(b.dataset.del){const it=items.find(i=>i.id==b.dataset.del);items=items.filter(i=>i!==it);render();openDay(it.date);toast({type:it.type,title:'Deleted',body:it.title})}
});
modal.addEventListener('change',e=>{const c=e.target.dataset.check;if(c){const it=setDone(+c,e.target.checked);e.target.closest('li').classList.toggle('done',it.done)}});
function openItem(id){
 const i=items.find(x=>x.id===id);if(!i)return;const t=TYPES[i.type];
 const rows=[['When',fmtDay(i.date)+(i.time?' · '+i.time:'')],[i.type==='bill'?'Category':'Who',i.who],['Where',i.where],[i.type==='bill'?'Amount':'Notes',i.notes]].filter(r=>r[1]);
 if(i.type==='bill')rows.push(['Status',i.date<=TODAY?'Paid':'Upcoming']);
 if(CHECK.includes(i.type))rows.push(['Status',i.done?'Done':'Not done yet']);
 openModal(`<span class="tag" style="--k:${kOf(i)}">${t.n}</span><h2>${esc(i.title)}</h2><dl>${rows.map(r=>`<dt>${r[0]}</dt><dd>${esc(r[1])}</dd>`).join('')}</dl>`);
 $('#mact').innerHTML=(CHECK.includes(i.type)?`<button class="pri" data-toggle="${i.id}">${i.done?'Mark not done':'Mark done'}</button>`:'')+(i.type!=='bill'?`<button data-edit="${i.id}">Edit</button>`:'')+`<button data-day="${i.date}">See the whole day</button><button class="ghost" data-close>Close</button>`;
}
function openDay(k){
 const its=dayItems(k),ts=dayTx(k),s=sums(ts);
 openModal(`<span class="tag" style="--k:var(--ink)">${relDay(k)}</span><h2>${fmtDay(k)}</h2>`+
  (its.length?`<ul class="mitems">${its.map(i=>`<li class="${i.done?'done':''}">${CHECK.includes(i.type)?`<input type="checkbox" data-check="${i.id}" ${i.done?'checked':''} aria-label="Done: ${esc(i.title)}">`:'<span style="width:22px;flex:none"></span>'}<button data-item="${i.id}"><i style="background:${kOf(i)}"></i><span>${esc(i.title)}</span><small>${TYPES[i.type].n}${i.time?' · '+esc(i.time):''}</small></button></li>`).join('')}</ul>`:'<p>Nothing scheduled.</p>')+
  `<h3 style="font-size:18px;margin:8px 0">Money</h3>`+(ts.length?`<ul class="mitems txl">${ts.map(t=>`<li><span>${esc(t.desc)}<small>${esc(t.cat)}${t.src?' · from upload':''}</small></span><b class="${t.amt>0?'inc':''}">${t.amt>0?'+':''}${money2(t.amt)}</b></li>`).join('')}<li><span><b>Net for the day</b></span><b>${money2(s.i-s.e)}</b></li></ul>`:'<p class="note">No income or spending recorded.</p>'));
 $('#mact').innerHTML=`<button class="pri" data-add="${k}">Add to this day</button><button class="ghost" data-close>Close</button>`;
}

/* ---------- add / edit form with colour wheel ---------- */
function wheelSvg(sel){
 const C=85,R=82,r=36,n=RAINBOW.length,P=(a,rad)=>`${(C+rad*Math.cos(a)).toFixed(2)} ${(C+rad*Math.sin(a)).toFixed(2)}`;
 return `<svg viewBox="0 0 170 170" role="radiogroup" aria-label="Colour">`+RAINBOW.map((c,i)=>{const a=-Math.PI/2+i*2*Math.PI/n-Math.PI/n,b=a+2*Math.PI/n;
  return `<path d="M${P(a,R)} A${R} ${R} 0 0 1 ${P(b,R)} L${P(b,r)} A${r} ${r} 0 0 0 ${P(a,r)}Z" fill="${c.c}" role="radio" tabindex="0" aria-label="${c.n}" aria-checked="${sel===c.c}" data-col="${c.c}" data-name="${c.n}"/>`}).join('')+
  `<circle class="def" cx="${C}" cy="${C}" r="${r-6}" fill="var(--soft)" role="radio" tabindex="0" aria-label="Default colour for the type" aria-checked="${!sel}" data-col="" data-name="Default"/><text x="${C}" y="${C+4}" text-anchor="middle" style="font:600 11px Inter;fill:var(--mute);pointer-events:none">Default</text></svg>`;
}
function openForm(it,date){
 const ed=!!it,v=it||{type:'event',title:'',date,time:'',who:'',where:'',notes:'',color:null};
 let col=v.color;
 openModal(`<span class="tag" style="--k:var(--c1)">${ed?'Edit':'New'}</span><h2>${ed?'Edit details':'Add to '+esc(shortDay(v.date))}</h2>
 <form class="form" id="frm" novalidate>
  <label class="full">Title<input id="f-title" value="${esc(v.title)}" placeholder="e.g. Grandma's birthday dinner" required></label>
  <label>Type<select id="f-type">${['event','task','errand','chore'].map(t=>`<option value="${t}"${t===v.type?' selected':''}>${TYPES[t].n}</option>`).join('')}</select></label>
  <label>Date<input type="date" id="f-date" value="${v.date}" required></label>
  <label>Time<input type="time" id="f-time" value="${to24(v.time)}"></label>
  <label>Who<input id="f-who" list="ppl" value="${esc(v.who)}" placeholder="Michael, Jordan…"></label>
  <datalist id="ppl">${[...PEOPLE,'Everyone'].map(p=>`<option value="${p}">`).join('')}</datalist>
  <label class="full">Where<input id="f-where" value="${esc(v.where)}"></label>
  <label class="full">Notes<textarea id="f-notes">${esc(v.notes)}</textarea></label>
  <div class="full"><span class="tag" style="--k:transparent;margin-bottom:6px">Colour on the calendar</span><div class="wheel" id="wheel"></div></div>
  <p class="err" id="ferr" role="alert"></p>
 </form>`);
 const drawWheel=()=>{const nm=(RAINBOW.find(c=>c.c===col)||{n:'Default for the type'}).n;$('#wheel').innerHTML=wheelSvg(col)+`<div class="sw"><i style="background:${col||TYPES[$('#f-type').value].k}"></i>${nm}</div>`};
 drawWheel();
 const pick=el=>{if(!el||el.dataset.col===undefined)return;col=el.dataset.col||null;const nm=el.dataset.name;drawWheel();$(`#wheel [data-name="${nm}"]`).focus()};
 $('#wheel').addEventListener('click',e=>pick(e.target.closest('[data-col]')));
 $('#wheel').addEventListener('keydown',e=>{const el=e.target.closest('[data-col]');if(!el)return;
  if(e.key==='Enter'||e.key===' '){e.preventDefault();pick(el)}
  if(['ArrowRight','ArrowLeft','ArrowUp','ArrowDown'].includes(e.key)){e.preventDefault();const all=[...$('#wheel').querySelectorAll('path[data-col]')];let i=all.indexOf(el);i=(Math.max(i,0)+(e.key==='ArrowRight'||e.key==='ArrowDown'?1:-1)+all.length)%all.length;pick(all[i])}});
 $('#f-type').addEventListener('change',drawWheel);
 const save=()=>{
  const title=$('#f-title').value.trim(),d=$('#f-date').value;
  if(!title||!d){$('#ferr').textContent=!title?'Give it a title.':'Pick a date.';(!title?$('#f-title'):$('#f-date')).focus();return}
  const o={title,date:d,type:$('#f-type').value,time:from24($('#f-time').value),who:$('#f-who').value.trim(),where:$('#f-where').value.trim(),notes:$('#f-notes').value.trim(),color:col};
  let target;if(ed){Object.assign(it,o);target=it}else{target={id:uid++,done:false,...o};items.push(target)}
  if(!d.startsWith(ym()))cur=new Date(parse(d).getFullYear(),parse(d).getMonth(),1);
  closeModal();render();toast({type:target.type,title:ed?'Changes saved':`${TYPES[target.type].n} added`,body:`${target.title} · ${shortDay(target.date)}${target.time?' at '+target.time:''}`});
 };
 $('#frm').addEventListener('submit',e=>{e.preventDefault();save()});
 $('#mact').innerHTML=`<button class="pri" id="fsave">${ed?'Save changes':'Add'}</button>${ed?`<button class="danger" data-del="${it.id}">Delete</button>`:''}<button class="ghost" data-close>Cancel</button>`;
 $('#fsave').onclick=save;
 $('#f-title').focus();
}

/* ---------- events page ---------- */
function renderEvents(){
 const upcoming=items.filter(i=>i.type==='event'&&i.date>=TODAY).sort(byTime);
 const next=upcoming[0],days=range(TODAY,14),wkEnd=addDays(TODAY,6-parse(TODAY).getDay());
 const in14=upcoming.filter(i=>i.date<=days[13]),thisWk=upcoming.filter(i=>i.date<=wkEnd);
 const cnt={};in14.forEach(i=>cnt[i.date]=(cnt[i.date]||0)+1);const busy=Object.keys(cnt).sort((a,b)=>cnt[b]-cnt[a]||(a<b?-1:1))[0];
 $('#v-events').innerHTML=`<div class="hero"><div class="f">${next?`<span class="tag" style="--k:${kOf(next)};color:inherit">Next up · ${relDay(next.date)}${next.time?' at '+esc(next.time):''}</span><h2>${esc(next.title)}</h2><p>${esc([next.where,next.who].filter(Boolean).join(' · '))}</p>`:'<h2>No events coming up</h2>'}
  <div class="row" style="margin-top:auto"><button class="pri" data-addev="${TODAY}">Add an event</button>${next?`<button data-item="${next.id}">Details</button>`:''}</div></div>
  <div class="stats" style="grid-template-columns:repeat(2,minmax(0,1fr))"><div><small>Rest of this week</small><strong>${thisWk.length}</strong></div><div><small>Next 14 days</small><strong>${in14.length}</strong></div>
  <div style="grid-column:1/-1"><small>Busiest day</small><strong>${busy?shortDay(busy):'None'}</strong><small>${busy?cnt[busy]+(cnt[busy]>1?' events':' event'):''}</small></div></div></div>
  <div class="toolbar"><h2>Next 14 days</h2><span class="note" style="margin:0">Click an event for details or Edit to change it.</span></div>
  <ul class="days">${days.map(k=>{const ev=in14.filter(i=>i.date===k);if(!ev.length)return '';return `<li class="drow"><h3>${relDay(k)}<small>${subDay(k)}</small></h3><div>${ev.map(i=>`<div class="ev" style="--k:${kOf(i)}"><time>${esc(i.time||'All day')}</time><div><h4><button class="ghost" style="padding:0;min-height:0;text-align:left" data-item="${i.id}">${esc(i.title)}</button></h4><p>${esc([i.where,i.who].filter(Boolean).join(' · '))}</p>${i.notes?`<p>${esc(i.notes)}</p>`:''}</div><button data-edit="${i.id}">Edit</button></div>`).join('')}</div></li>`}).join('')||'<li class="drow"><p>Nothing in the next two weeks.</p></li>'}</ul>`;
}
/* ---------- chores page ---------- */
function renderChores(){
 const start=addDays(TODAY,-parse(TODAY).getDay()),end=addDays(start,6);
 const ch=items.filter(i=>i.type==='chore');
 const wk=ch.filter(i=>i.date>=start&&i.date<=end),left=wk.filter(i=>!i.done),doneN=wk.length-left.length;
 const overdue=ch.filter(i=>!i.done&&i.date<TODAY&&i.date>=addDays(TODAY,-14)).sort(byTime);
 const next=ch.filter(i=>!i.done&&i.date>=TODAY).sort(byTime)[0];
 const days=range(TODAY,14);
 const row=i=>`<div class="task ${i.done?'done':''}"><input type="checkbox" data-check="${i.id}" ${i.done?'checked':''} aria-label="Done: ${esc(i.title)}, ${esc(shortDay(i.date))}"><i style="background:${kOf(i)}"></i><button class="t" data-item="${i.id}"><span>${esc(i.title)}</span><small>${esc(i.who)}${i.time?' · '+esc(i.time):''}${i.date<TODAY?' · '+shortDay(i.date):''}</small></button><button class="ghost" data-edit="${i.id}">Edit</button></div>`;
 $('#v-chores').innerHTML=`<div class="hero"><div class="f"><h2>${left.length?`${left.length} chore${left.length>1?'s':''} left this week`:'Every chore is done this week'}</h2>
  <p>${doneN} of ${wk.length} done${next?` · next: ${esc(next.title)}, ${relDay(next.date).toLowerCase()}${next.time?' at '+esc(next.time):''} (${esc(next.who)})`:''}</p>
  <div class="prog"><i style="width:${wk.length?doneN/wk.length*100:0}%"></i></div>
  <div class="row" style="margin-top:auto"><button class="pri" data-addch="${TODAY}">Add a chore</button></div></div>
  <div class="side"><h3>This week by person</h3>${PEOPLE.map(p=>{const mine=wk.filter(i=>i.who===p),d=mine.filter(i=>i.done).length;return `<div class="who"><span>${p}</span><div class="prog"><i style="width:${mine.length?d/mine.length*100:0}%"></i></div><b>${d}/${mine.length}</b></div>`}).join('')}
  <p class="note" style="margin:0">Checking a chore off here crosses it out on the calendar too.</p></div></div>
  ${overdue.length?`<div class="toolbar"><h2>Missed</h2></div><ul class="days"><li class="drow"><h3>Past two weeks<small>${overdue.length} not checked off</small></h3><div>${overdue.map(row).join('')}</div></li></ul>`:''}
  <div class="toolbar"><h2>Next 14 days</h2></div>
  <ul class="days">${days.map(k=>{const c=ch.filter(i=>i.date===k).sort(byTime);if(!c.length)return '';return `<li class="drow"><h3>${relDay(k)}<small>${subDay(k)}</small></h3><div>${c.map(row).join('')}</div></li>`}).join('')}</ul>`;
}
for(const id of ['#v-events','#v-chores']){
 $(id).addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;
  if(b.dataset.item)openItem(+b.dataset.item);else if(b.dataset.edit)openForm(items.find(i=>i.id==b.dataset.edit));
  else if(b.dataset.addev)openForm(null,b.dataset.addev);
  else if(b.dataset.addch){openForm(null,b.dataset.addch);$('#f-type').value='chore';$('#f-type').dispatchEvent(new Event('change'))}});
 $(id).addEventListener('change',e=>{const c=e.target.dataset.check;if(c)setDone(+c,e.target.checked)});
}

/* ---------- budget ---------- */
function monthTx(){return tx.filter(t=>inMonth(t.date)).sort((a,b)=>a.date<b.date?-1:a.date>b.date?1:a.id-b.id)}
function spentBy(){const o={};CATS.forEach(c=>o[c]=0);monthTx().forEach(t=>{if(t.amt<0&&o[t.cat]!==undefined)o[t.cat]-=t.amt});return o}
function renderBudget(){
 const m=cur.getMonth(),sp=spentBy(),s=sums(monthTx());
 const tb=CATS.reduce((a,c)=>a+budgets[c],0),ts=CATS.reduce((a,c)=>a+sp[c],0);
 const top=CATS.slice().sort((a,b)=>sp[b]-sp[a])[0];
 $('#bhead').textContent=tb-ts>=0?`${money(tb-ts)} left to spend in ${MONTHS[m]}`:`${money(ts-tb)} over budget in ${MONTHS[m]}`;
 $('#bsub').textContent=ts?`${top} is the biggest category at ${money(sp[top])}, ${Math.round(sp[top]/ts*100)}% of spending.`:'No spending yet this month.';
 $('#bstats').innerHTML=`<div><small>Income</small><strong class="inc">${money(s.i)}</strong></div><div><small>Spent</small><strong>${money(ts)}</strong></div><div><small>Budgeted</small><strong>${money(tb)}</strong></div>`;
 $('#btable').innerHTML=`<thead><tr><th></th><th>Category</th><th style="text-align:right">Budgeted</th><th style="text-align:right">Spent</th><th style="text-align:right">Remaining</th></tr></thead><tbody>`+
  CATS.map((c,ix)=>{const r=budgets[c]-sp[c],p=Math.min(100,budgets[c]?sp[c]/budgets[c]*100:100);return `<tr><td class="rn">${ix+1}</td><td style="padding:6px 8px"><span class="tag" style="--k:${catColor(c)};color:var(--ink)">${c}</span><div class="bar"><i class="${r<0?'over':''}" style="width:${p}%"></i></div></td><td><input class="n" data-b="${c}" inputmode="decimal" value="${(budgets[c]/100).toFixed(2)}" aria-label="${c} budget"></td><td class="n">${money2(sp[c])}</td><td class="n ${r<0?'over-t':''}">${money2(r)}</td></tr>`}).join('')+
  `</tbody><tfoot><tr><td class="rn">Σ</td><td style="padding:6px 8px">Total</td><td class="n">${money2(tb)}</td><td class="n">${money2(ts)}</td><td class="n">${money2(tb-ts)}</td></tr></tfoot>`;
 $('#ttable').innerHTML=`<thead><tr><th></th><th>Date</th><th>Description</th><th>Category</th><th style="text-align:right">Amount</th></tr></thead><tbody>`+
  monthTx().map((t,ix)=>`<tr><td class="rn">${ix+1}</td><td><input type="date" data-t="${t.id}" data-f="date" value="${t.date}" style="min-width:9.5em"></td><td><input data-t="${t.id}" data-f="desc" value="${esc(t.desc)}" style="min-width:11em"></td><td><select data-t="${t.id}" data-f="cat" style="min-width:8em">${['Income',...CATS].map(c=>`<option${c===t.cat?' selected':''}>${c}</option>`).join('')}</select></td><td><input class="n" data-t="${t.id}" data-f="amt" inputmode="decimal" value="${(t.amt/100).toFixed(2)}" style="min-width:7em"></td></tr>`).join('')+`</tbody>`;
 drawPie(sp,ts);drawHeat();
 const ub=items.filter(i=>i.type==='bill'&&i.date>TODAY).sort(byTime).slice(0,6);
 $('#bills').innerHTML=ub.map(b=>`<li><i style="background:var(--c8)"></i><span>${esc(b.title)}<small>${fmtDay(b.date)}</small></span><b>${money2(b.amt)}</b></li>`).join('');
}
$('#btable').addEventListener('change',e=>{const c=e.target.dataset.b;if(!c)return;const v=Math.round(parseFloat(e.target.value.replace(/[^0-9.\-]/g,''))*100);if(!isNaN(v))budgets[c]=v;render()});
$('#ttable').addEventListener('change',e=>{const el=e.target,t=tx.find(x=>x.id==el.dataset.t);if(!t)return;const f=el.dataset.f;
 if(f==='amt'){const v=Math.round(parseFloat(el.value.replace(/[^0-9.\-]/g,''))*100);if(!isNaN(v))t.amt=v}
 else if(f==='date'){if(el.value)t.date=el.value}else t[f]=el.value;
 if(f==='cat'&&t.cat==='Income'&&t.amt<0)t.amt=-t.amt;if(f==='cat'&&t.cat!=='Income'&&t.amt>0)t.amt=-t.amt;render()});
$('#addrow').onclick=()=>{const k=TODAY.startsWith(ym())?TODAY:ym()+'-01';tx.push({id:uid++,date:k,desc:'New expense',cat:'Groceries',amt:-1000});render();const last=[...$('#ttable').querySelectorAll('input[data-f=desc]')].find(i=>i.value==='New expense');last&&(last.focus(),last.select())};

const tip=$('#tip');
const showTip=(e,t)=>{tip.textContent=t;tip.style.display='block';tip.style.left=Math.min(innerWidth-230,e.clientX+12)+'px';tip.style.top=(e.clientY+14)+'px'};
const hideTip=()=>tip.style.display='none';
function drawPie(sp,tot){
 const cats=CATS.filter(c=>sp[c]>0);let a=-Math.PI/2,paths='';const R=100,r=62,C=110;
 cats.forEach(c=>{const f=sp[c]/tot,a2=a+f*Math.PI*2,lg=f>.5?1:0,p=(ang,rad)=>`${(C+rad*Math.cos(ang)).toFixed(2)} ${(C+rad*Math.sin(ang)).toFixed(2)}`;
  paths+=f>=.9999?`<circle cx="${C}" cy="${C}" r="${(R+r)/2}" fill="none" stroke="${catColor(c)}" stroke-width="${R-r}" data-c="${c}"/>`
   :`<path d="M${p(a,R)} A${R} ${R} 0 ${lg} 1 ${p(a2,R)} L${p(a2,r)} A${r} ${r} 0 ${lg} 0 ${p(a,r)}Z" fill="${catColor(c)}" data-c="${c}"/>`;a=a2});
 $('#pie').innerHTML=tot?`<svg viewBox="0 0 220 220" role="img" aria-label="Spending by category">${paths}<text x="110" y="106" text-anchor="middle" style="font:700 22px 'Space Grotesk',sans-serif;fill:var(--ink)">${money(tot)}</text><text x="110" y="128" text-anchor="middle" style="font:12px Inter;fill:var(--mute)">spent</text></svg><ul class="plist">${CATS.slice().sort((x,y)=>sp[y]-sp[x]).map(c=>`<li><i style="background:${catColor(c)}"></i><span>${c}</span><b>${money(sp[c])}</b><em>${Math.round(sp[c]/tot*100)}%</em></li>`).join('')}</ul>`:'<p class="note">No spending recorded for this month yet.</p>';
 $('#pie').querySelectorAll('[data-c]').forEach(el=>{el.addEventListener('mousemove',e=>showTip(e,`${el.dataset.c}: ${money2(sp[el.dataset.c])} (${Math.round(sp[el.dataset.c]/tot*100)}%)`));el.addEventListener('mouseleave',hideTip)});
}
function drawHeat(){
 const y=cur.getFullYear(),m=cur.getMonth(),n=new Date(y,m+1,0).getDate(),first=new Date(y,m,1).getDay();
 const vals=[];for(let d=1;d<=n;d++){const k=key(y,m,d);vals.push({k,d,v:sums(dayTx(k)).e,f:k>TODAY})}
 const mx=Math.max(1,...vals.map(v=>v.v));
 $('#heattitle').textContent=`Daily spending in ${MONTHS[m]}`;
 $('#heat').innerHTML=['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].map(d=>`<div class="h">${d}</div>`).join('')+'<div class="e"></div>'.repeat(first)+
  vals.map(o=>{const s=step(o.v,mx),bg=o.f?'transparent':s<0?'var(--soft)':SEQ[s],fg=o.f||s<0?'var(--mute)':s>=3?'#fff':'#0b0b0b';return `<div data-day="${o.k}" data-v="${o.v}" style="background:${bg};color:${fg};${o.f?'border:1px dashed var(--line)':''}">${o.d}<span>${o.f?'':money(o.v)}</span></div>`}).join('');
 $('#scale').innerHTML=`Less <i style="background:var(--soft)"></i>${SEQ.map(c=>`<i style="background:${c}"></i>`).join('')} More · darkest is ${money(mx)} in a day`;
}
$('#heat').addEventListener('click',e=>{const c=e.target.closest('[data-day]');c&&openDay(c.dataset.day)});
$('#heat').addEventListener('mousemove',e=>{const c=e.target.closest('[data-day]');if(!c)return hideTip();showTip(e,`${fmtDay(c.dataset.day)}: ${c.dataset.day>TODAY?'not yet':money2(+c.dataset.v)+' spent'}`)});
$('#heat').addEventListener('mouseleave',hideTip);

/* ---------- upload (mocked) ---------- */
let upTimer=null;const stopUpload=()=>{clearInterval(upTimer);upTimer=null};
function openUpload(){
 openModal(`<span class="tag" style="--k:var(--c1)">Import</span><h2>Upload a statement</h2><p>Add a photo or screenshot of a bank statement or transaction list. The app reads it and adds each transaction to the budget and the calendar.</p><label class="drop" id="drop">Drop an image here, or choose one<input type="file" id="file" accept="image/*,.pdf"></label><p class="note">Prototype: reading is simulated, and any image returns the same sample transactions.</p>`);
 $('#mact').innerHTML=`<button class="ghost" data-close>Cancel</button>`;
 const drop=$('#drop');
 drop.addEventListener('dragover',e=>{e.preventDefault();drop.style.borderColor='var(--ink)'});
 drop.addEventListener('drop',e=>{e.preventDefault();e.dataTransfer.files[0]&&readFile(e.dataTransfer.files[0])});
 $('#file').addEventListener('change',e=>e.target.files[0]&&readFile(e.target.files[0]));
}
function readFile(f){
 const url=f.type.startsWith('image/')?URL.createObjectURL(f):'';
 modal.innerHTML=`<span class="tag" style="--k:var(--c1)">Import</span><h2>Reading ${esc(f.name)}</h2>${url?`<img class="prev" src="${url}" alt="Uploaded statement">`:''}<div class="pbar"><i id="pg"></i></div><p id="pgt" class="note">Finding transactions…</p><div class="row" id="mact"><button class="ghost" data-close>Cancel</button></div>`;
 let p=0;stopUpload();upTimer=setInterval(()=>{p+=12;$('#pg').style.width=Math.min(p,100)+'%';$('#pgt').textContent=p<40?'Finding transactions…':p<80?'Matching categories…':'Almost done…';if(p>=100){stopUpload();showFound(url)}},180);
}
function showFound(url){
 const y=cur.getFullYear(),m=cur.getMonth(),last=TODAY.startsWith(ym())?NOW.getDate():new Date(y,m+1,0).getDate();
 const d=o=>key(y,m,Math.max(1,last-o));
 const F=[[d(0),'Whole Foods Market','Groceries',-8734],[d(1),'Chevron 0421','Transport',-5212],[d(1),'Netflix.com','Fun',-1549],[d(2),'Target T-1123','Kids',-4318],[d(3),'Venmo from Sam','Income',4000]];
 modal.innerHTML=`<span class="tag" style="--k:var(--c3)">Import</span><h2>Found ${F.length} transactions</h2>${url?`<img class="prev" src="${url}" alt="Uploaded statement">`:''}<p>Uncheck anything you don't want added. You can fix categories later in the budget sheet.</p><ul class="mitems">${F.map((t,i)=>`<li><input type="checkbox" id="f${i}" checked><label for="f${i}" style="margin-right:auto;padding:6px 0">${esc(t[1])}<small style="display:block;color:var(--mute)">${fmtDay(t[0])} · ${t[2]}</small></label><b class="${t[3]>0?'inc':''}">${t[3]>0?'+':''}${money2(t[3])}</b></li>`).join('')}</ul><div class="row" id="mact"><button class="pri" id="imp">Add to budget and calendar</button><button class="ghost" data-close>Cancel</button></div>`;
 $('#imp').onclick=()=>{let n=0;F.forEach((t,i)=>{if($('#f'+i).checked){tx.push({id:uid++,date:t[0],desc:t[1],cat:t[2],amt:t[3],src:'upload'});n++}});closeModal();render();toast({type:'task',title:`Added ${n} transactions`,body:'They now show on the calendar days and in the budget sheet.'})};
}
$('#upl').onclick=openUpload;$('#upl2').onclick=openUpload;

/* ---------- notifications ---------- */
function notifs(){
 const soon=k=>{const d=(parse(k)-parse(TODAY))/864e5;return d>=0&&d<=7};
 const L=items.filter(i=>soon(i.date)&&!i.done&&(i.type==='bill'||i.type==='event'||i.type==='chore')).sort(byTime);
 const g={bill:'Upcoming bills',event:'Event reminders',chore:'Chores'};
 return Object.keys(g).map(t=>({t,h:g[t],l:L.filter(i=>i.type===t).slice(0,5).map(i=>({...i,rel:relDay(i.date)}))}));
}
function renderNotifs(){
 const N=notifs();$('#badge').textContent=N.reduce((a,g)=>a+g.l.length,0);
 $('#nlist').innerHTML=N.map(g=>`<li><h4>${g.h}</h4>${g.l.length?g.l.map(i=>`<button class="it" data-item="${i.id}" style="margin:8px 0">${esc(i.title)}${i.type==='bill'?' · '+money2(i.amt):''}<small>${i.rel}${i.time?' at '+esc(i.time):''}${i.type==='chore'?' · '+esc(i.who):''}</small></button>`).join(''):'<small>Nothing in the next 7 days.</small>'}</li>`).join('');
}
$('#nlist').addEventListener('click',e=>{const b=e.target.closest('[data-item]');if(b){$('#panel').classList.remove('on');openItem(+b.dataset.item)}});
$('#bell').onclick=()=>{$('#panel').classList.add('on');$('#pclose').focus()};
$('#pclose').onclick=()=>$('#panel').classList.remove('on');
function toast(o){
 const el=document.createElement('div');el.className='toast';
 el.innerHTML=`<span class="tag" style="--k:${TYPES[o.type].k}">${o.kind||TYPES[o.type].n}</span><strong>${esc(o.title)}</strong><p>${esc(o.body)}</p><div class="row" style="margin:0">${o.id&&o.type==='chore'?`<button class="pri" data-a="done">Done</button><button data-a="snooze">Snooze 1 hr</button>`:o.id?`<button class="pri" data-a="open">View</button>`:''}<button data-a="x">Dismiss</button></div>`;
 el.addEventListener('click',e=>{const a=e.target.closest('button')?.dataset.a;if(!a)return;
  if(a==='done'){const it=items.find(i=>i.id===o.id);if(it){it.done=true;render()}}
  if(a==='open')openItem(o.id);
  if(a==='snooze')setTimeout(()=>toast(o),8000);
  el.remove()});
 $('#toasts').appendChild(el);if(!o.id)setTimeout(()=>el.remove(),4000);
}
const choreToast=c=>toast({type:'chore',kind:'Chore reminder',id:c.id,title:c.title,body:`${c.who}'s turn · ${c.rel}${c.time?' at '+c.time:''}`});
function demoToasts(){
 const N=notifs(),pick=t=>N.find(g=>g.t===t).l[0];
 const c=pick('chore'),b=pick('bill'),v=pick('event');
 if(c)setTimeout(()=>choreToast(c),300);
 if(b)setTimeout(()=>toast({type:'bill',kind:'Bill coming up',id:b.id,title:`${b.title} · ${money2(b.amt)}`,body:`Due ${b.rel.toLowerCase()}`}),1400);
 if(v)setTimeout(()=>toast({type:'event',kind:'Event reminder',id:v.id,title:v.title,body:`${v.rel}${v.time?' at '+v.time:''}${v.where?' · '+v.where:''}`}),2500);
}
$('#demo').onclick=()=>{$('#panel').classList.remove('on');demoToasts()};

/* ---------- routing ---------- */
const VIEWS=['calendar','events','chores','budget'];
function render(){
 const v=VIEWS.includes(location.hash.slice(1))?location.hash.slice(1):'calendar';
 VIEWS.forEach(x=>{$('#v-'+x).hidden=x!==v;$('#nav-'+x).removeAttribute('aria-current')});
 $('#nav-'+v).setAttribute('aria-current','page');
 ({calendar:renderCal,events:renderEvents,chores:renderChores,budget:renderBudget})[v]();renderNotifs();
}
addEventListener('hashchange',()=>{render();scrollTo(0,0)});
render();
setTimeout(()=>{const c=notifs().find(g=>g.t==='chore').l[0];c&&choreToast(c)},2500);
}
