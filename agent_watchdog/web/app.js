'use strict';
const $ = id => document.getElementById(id);
const put = (id,text) => $(id).textContent = text;
const make = (type,text,cls='') => {
  const el = document.createElement(type);
  el.className=cls;
  el.textContent=text;
  return el;
};
const get = async path => {
  const res=await fetch(path);
  if(!res.ok) throw Error('Session unavailable');
  return res.json();
};
const clock = t => new Date(t*1000).toLocaleTimeString('en-GB');
const cap = s => s[0].toUpperCase()+s.slice(1);
let events=[], selected='', level='', page=0, state='', notify=false, known=null, busy=false;
const size=50;
function detail(e){
  put('why', e.reason);
  $('facts').replaceChildren();
  for(const [k,v] of Object.entries({
    'Full path':e.path, 'Operation':cap(e.op), 'Scope':cap(e.scope),
    'Process':e.process+' · PID '+e.pid, 'Parent PID':e.ppid||'Unavailable',
    ...(e.supervisor && e.supervisor!==e.ppid ? {'Supervising runtime PID':e.supervisor}:{}),
    'Severity':cap(e.level), 'Review score':e.score+' / 100',
    'Time':new Date(e.ts*1000).toLocaleString(), 'Session':e.session
  })) $('facts').append(make('dt',k),make('dd',v));
  $('detail').showModal();
}
function render(){
  const q=$('search').value.toLowerCase();
  const filtered = events.filter(e=>
    ($('runtime').checked || !e.reason.startsWith('Runtime dependency')) &&
    (!$('op').value || $('op').value===e.op) &&
    (!level || e.level===level) &&
    [e.process,e.path,e.pid,e.reason].join(' ').toLowerCase().includes(q));
  if($('order').value) filtered.sort((a,b)=>b.score-a.score);
  $('rows').replaceChildren();
  page=Math.max(0,Math.min(page,Math.ceil(filtered.length/size)-1));
  const start=page*size;
  for(const e of filtered.slice(start,start+size)){
    const tr=make('tr',''); tr.dataset.row=e.id;tr.tabIndex=0;
    const path=e.path.replace(/.*[\\/]watchdog-demo-[^\\/]+[\\/]/,'').replaceAll('\\','/');
    for(const value of [clock(e.ts),cap(e.op),path,e.process+'  /  '+e.pid])tr.append(make('td',value));
    const pill=make('td','');pill.append(make('span',cap(e.level),'pill '+e.level));
    tr.append(pill,make('td',e.score));tr.title=e.reason;
    tr.onclick=()=>detail(e);
    tr.onkeydown=ev=>{if(ev.key==='Enter')detail(e)};
    $('rows').append(tr);
  }
  put('result',filtered.length ? (start+1)+'–'+Math.min(start+size,filtered.length)+' of '+filtered.length+' events' : 'No events match the current filters.');
  $('prev').disabled=page===0;$('next').disabled=start+size>=filtered.length;
  $('tabs').replaceChildren();
  for(const [key,title] of Object.entries({'':'All events',high:'High',review:'Review',info:'Info'})){
    const btn=make('button',title,key===level?'chosen':'');
    btn.onclick=()=>{level=key;page=0;render()};
    $('tabs').append(btn);
  }
}
async function update(){
  if(busy)return;
  busy=true;
  try {
    const sessions=await get('sessions');
    put('notice','');
    $('empty').hidden=!!sessions.length;$('workspace').hidden=!sessions.length;
    if(!sessions.length)return;
    if(notify && known) for(const s of sessions) {
      if(s.high>(known[s.id]||0)) new Notification('Watchdog · '+s.label,{body:'New high-severity file activity. Open the local timeline for details.'});
    }
    known=Object.fromEntries(sessions.map(s=>[s.id,s.high]));
    const current=JSON.stringify([sessions,selected]);
    if(state===current)return;
    const s=sessions.find(s=>s.id===selected)||sessions[0];
    events=await get('events/'+s.id);
    state=current;
    $('session').replaceChildren(new Option('Latest session',''));
    for(const item of sessions)$('session').add(new Option(item.label+' · '+clock(item.started)+' · '+item.id,item.id));
    $('session').value=selected;
    put('name',s.label);
    put('meta',new Date(s.started*1000).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'})+' · '+clock(s.started)+' · '+s.collector+' · '+(s.finished?'Exit '+s.exit_code:'Open session')+' · '+s.id);
    $('download').href='export/'+s.id;
    $('stats').replaceChildren();
    for(const [key,val] of Object.entries({'Total events':s.total,'High severity':s.high,'Needs review':s.review,'Processes':new Set(events.map(e=>e.pid)).size})){
      const box=make('div',key,'stat');box.append(make('b',val));$('stats').append(box);
    }
    put('coverage',(s.collector==='portable'?'Portable mode records file requests. A request can fail.':'Native coverage varies by operating system. Remember that an open can precede a read.')+' Select an event for its full path and parent PID. Scores rank review priority.');
    render();
  }catch{put('notice','Connection lost. Waiting for the local Watchdog server.')}
  finally{busy=false}
}
$('session').onchange=()=>{selected=$('session').value;level='';page=0;update()};
for(const key of ['search','runtime','order','op'])$(key).oninput=()=>{page=0;render()};
$('prev').onclick=()=>{page--;render()};$('next').onclick=()=>{page++;render()};
$('notify').onclick=async()=>{
  if(!('Notification' in window))return put('notify','Alerts unavailable');
  notify=!notify && (await Notification.requestPermission())==='granted';
  put('notify',notify?'Alerts on':Notification.permission==='denied'?'Alerts blocked':'Enable alerts');
};
update();setInterval(update,2200);
