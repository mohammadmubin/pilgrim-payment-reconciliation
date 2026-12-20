const el = id => document.getElementById(id);
const fmt = new Intl.NumberFormat('en-IN', {style: 'currency', currency: 'INR'});
const cash = paise => fmt.format(paise/100);
const title = value => value.replaceAll('_',' ').toLowerCase().replace(/^./, c=>c.toUpperCase()).replace('Cod ','COD ');
const node = (tag,text,cl='') => {
  const item = document.createElement(tag);
  item.textContent = text;
  item.className = cl;
  return item;
};
let data, page=0, busy=false;
const size=10;
function render(){
  const term=el('search').value.trim().toLowerCase();
  const type=el('type').value;
  const rows=data.findings.filter(r=>(!type || type===r.issue_type) &&
    [r.order_id,r.payment_id,r.explanation,title(r.issue_type)].join(' ').toLowerCase().includes(term));
  rows.sort((a,b)=>(a.amount-b.amount)*(el('sort').value==='desc'?-1:1));
  page=Math.min(page,Math.max(Math.ceil(rows.length/size)-1,0));
  el('rows').replaceChildren();
  for (const r of rows.slice(page*size,(page+1)*size)) {
    const tr=node('tr',''), issue=node('td',''), id=node('td','');
    const category=r.issue_type.includes('BANK')?'bank':r.issue_type.includes('REFUND')||r.issue_type.includes('DUPLICATE')?'review':'';
    issue.append(node('span',title(r.issue_type),'tag '+category));
    if(r.order_id){
      const link=node('button',r.order_id,'orderlink');
      link.onclick=()=>lookup(r.order_id);
      id.append(link);
    }
    id.append(node('span',r.payment_id,'ref'));
    const risk=node('td',cash(r.amount));
    risk.title='Net impact '+cash(r.impact);
    tr.append(issue,id,node('td',r.explanation),risk);
    el('rows').append(tr);
  }
  el('shown').textContent=rows.length ? (page*size+1)+'–'+Math.min(rows.length,(page+1)*size)+' of '+rows.length : 'No matching exceptions';
  el('count').textContent=rows.length;
  el('prev').disabled=page===0;
  el('next').disabled=(page+1)*size>=rows.length;
}
async function lookup(id){
  if(!el('drawer').open) el('drawer').showModal();
  el('order').value=id;
  el('steps').replaceChildren();
  el('result').textContent='';
  if(!id){ el('order').focus(); return; }
  try{
    const res=await fetch('/api/orders/'+encodeURIComponent(id));
    if(!res.ok){el('result').textContent='Order not found in this period.'; return;}
    const info=await res.json();
    if(el('order').value!==id) return;
    for(const s of info.history) el('steps').append(node('li',s));
  }catch{el('result').textContent='Could not load this order.';}
}
el('close').onclick=()=>el('drawer').close();
el('find').onsubmit=e=>{e.preventDefault();lookup(el('order').value.trim().toUpperCase());};
el('lookup').onclick=()=>lookup('');
for(const id of ['search','sort','type']) el(id).oninput=()=>{page=0;if(data)render();};
el('prev').onclick=()=>{page--;render();};
el('next').onclick=()=>{page++;render();};
async function refresh(){
  if(busy) return;
  busy=true;
  try{
    if(data){
      const count=await (await fetch('/api/count')).json();
      if(data.events===count.events){
        el('status').textContent=count.events.toLocaleString('en-IN')+' verified events';
        return;
      }
    }
    const res=await fetch('/api/report');
    if(!res.ok) throw Error('Report unavailable');
    data=await res.json();
    el('status').textContent=data.events.toLocaleString('en-IN')+' verified events';
    const period=new Date(data.period+'-01T12:00:00').toLocaleString('en-IN',{month:'long',year:'numeric'});
    el('dates').textContent=period.toUpperCase()+'  /  INR';
    const cutoff=new Date(data.cutoff+'T12:00:00').toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'});
    el('context').textContent=data.orders.toLocaleString('en-IN')+' orders  ·  Bank records through '+cutoff+'  ·  '+data.resolved+' reversed duplicate charges';
    const t=data.totals;
    for(const k of ['expected','received','transit','impact']) el(k).textContent=cash(t[k]);
    el('check').textContent=t.residual===0?'✓ Totals balance':'Unexplained difference '+cash(t.residual);
    el('breakdown').textContent='Store total '+cash(t.gross)+' − gateway fees and tax '+cash(t.fees)+' − regular refunds '+cash(t.refunds)+' − dispute deductions '+cash(t.disputes)+' = '+cash(t.expected)+'. Expected net equals bank credits plus money in transit plus signed exceptions. Remaining difference: '+cash(t.residual)+'.';
    const last=el('type').value;
    el('type').replaceChildren(new Option('All issue types',''));
    const types=[...new Set(data.findings.map(f=>f.issue_type))].sort();
    for(const type of types) el('type').add(new Option(title(type),type));
    if(types.includes(last)) el('type').value=last;
    render();
  } catch {el('status').textContent='Disconnected · retrying';}
  finally{busy=false;}
}
refresh();
setInterval(refresh,5000);
