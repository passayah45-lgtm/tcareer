const {useState, useEffect, useRef} = React;
const {LayoutDashboard, Users, Mail, GraduationCap, Presentation, Building2, ChevronDown, ChevronLeft,
  ChevronRight, CalendarDays, BookOpenCheck, BriefcaseBusiness, UserRoundPlus, ChartLine, ChartColumn,
  ArrowUpRight, ArrowDownRight, ArrowRight, FlaskConical, LogOut, X, ShieldCheck, Eye, LockKeyhole,
  BellRing, History, Inbox, Check, CircleAlert} = LucideReact;
const roles = [
  ['student','Students', GraduationCap,'#245ff2'],
  ['instructor','Instructors', Presentation,'#0cae91'],
  ['recruiter','Organisations', Building2,'#ffae3e'],
];
const metrics = [
  ['total','New registrations',UserRoundPlus,'#245ff2'],
  ['trials','Trials booked',CalendarDays,'#049e88'],
  ['lessons','Lessons completed',BookOpenCheck,'#8258e7'],
  ['jobs','Jobs posted',BriefcaseBusiness,'#de8613'],
];
const views = [['Overview',LayoutDashboard],['Registrations',Users],['Gmail alerts',Mail]];
const fmt = n => n.toLocaleString('en-US');
const sum = (rows,key) => rows.reduce((n,row)=>n+row[key],0);
const date = (d,year=false) => new Date(d+'T00:00:00Z').toLocaleDateString('en-US',{
  timeZone:'UTC',month:'short',day:'numeric',...(year?{year:'numeric'}:{})});
const roleTitle = key => roles.find(([k])=>k===key)[1];
function Brand() {
  return <div className="brand"><img src="/owner/assets/brand.png" alt=""/>T-Career</div>;
}
function Dropdown({title, value, options, change, icon:Icon}) {
  return <label className="select">{Icon && <Icon size={17}/>}
    <select aria-label={title} value={value} onChange={e=>change(e.target.value)}>
      {options.map(([id,text])=><option key={id} value={id}>{text}</option>)}
    </select><ChevronDown size={15}/></label>;
}

function linePath(points) {
  return points.reduce((path,[x,y],i)=>{
    if (!i) return 'M'+x+','+y;
    const [px,py]=points[i-1], half=(px+x)/2;
    return path+' C'+half+','+py+' '+half+','+y+' '+x+','+y;
  },'');
}
function Metric({metric,rows,prior}) {
  const [key,title,Icon,color]=metric, value=sum(rows,key), prev=sum(prior,key);
  const values=rows.map(r=>r[key]), max=Math.max(...values), min=Math.min(...values);
  const comparable=prior.length===rows.length;
  const pct=comparable && prev ? 100*(value-prev)/prev : null;
  const line=linePath(values.map((v,i)=>[i*96/Math.max(1,values.length-1)+2,34-29*(v-min)/(max-min||1)]));
  const Arrow=pct<0 ? ArrowDownRight : ArrowUpRight;
  return <article className="metric panel" style={{'--tone':color}}>
    <h2><span className="tile"><Icon size={18}/></span>{title}</h2>
    <div className="stat"><strong>{fmt(value)}</strong>
      {values.length>1&&<svg viewBox="0 0 100 45" aria-hidden="true">
        <defs><linearGradient id={'g'+key} x2="0" y2="1">
          <stop stopColor={color} stopOpacity=".22"/><stop offset="1" stopColor={color} stopOpacity="0"/>
        </linearGradient></defs>
        <path d={line+' V45 H2Z'} fill={'url(#g'+key+')'}/>
        <path d={line} fill="none" stroke={color} strokeWidth="2.2" strokeLinecap="round"/>
      </svg>}
    </div>
    <div className="delta">{pct!==null && <b className={pct<0?'down':''}><Arrow size={15}/>{Math.abs(pct).toFixed(1)}%</b>}
      {comparable?'vs prior '+prior.length+' days':'Since reporting began'}</div>
  </article>;
}

function Trend({rows}) {
  const [field,setField]=useState('total'), [mode,setMode]=useState('line'), [focus,setFocus]=useState(null);
  const [key,title,,color]=[['total','All accounts',Users,'#245ff2'],...roles].find(([k])=>k===field);
  const values=rows.map(r=>r[key]), ceiling=Math.max(4,Math.ceil(Math.max(...values)/20)*20);
  const x=i=>rows.length===1?50:3+94*i/(rows.length-1), y=n=>100-n*100/ceiling;
  const points=values.map((v,i)=>[x(i),y(v)]), line=linePath(points);
  const ticks=Array.from(new Set([0,1,2,3,4,5,6].map(n=>Math.round(n*(rows.length-1)/6))));
  const current=rows[focus];
  return <section className="plot panel">
    <div className="section-head"><h2>Registration trend</h2>
      <div className="tools"><Dropdown title="Account type" value={field} options={[[ 'total','All accounts'],...roles]} change={setField}/>
        <div className="modes">{[['line',ChartLine],['bar',ChartColumn]].map(([type,Icon])=>
          <button key={type} aria-label={type+' chart'} title={type==='line'?'Line chart':'Bar chart'}
            aria-pressed={type===mode} onClick={()=>setMode(type)}><Icon size={17}/></button>)}</div>
      </div>
    </div>
    <div className="canvas" style={{'--tone':color}} tabIndex={0} role="group" aria-label={title+' daily registrations'}
      onPointerMove={e=>{const box=e.currentTarget.getBoundingClientRect();
        setFocus(Math.min(rows.length-1,Math.max(0,Math.round(((e.clientX-box.left)/box.width*100-3)/94*(rows.length-1)))));}}
      onPointerLeave={()=>setFocus(null)} onBlur={()=>setFocus(null)}
      onFocus={()=>setFocus(rows.length-1)}
      onKeyDown={e=>{if(e.key==='Escape')setFocus(null);
        if(['ArrowLeft','ArrowRight'].includes(e.key))setFocus(Math.min(rows.length-1,Math.max(0,(focus??0)+(e.key==='ArrowLeft'?-1:1))));}}>
      {[0,1,2,3,4].map(i=><div key={i} className="gridline" style={{top:25*i+'%'}}><span>{ceiling-i*ceiling/4}</span></div>)}
      <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
        <defs><linearGradient id="area" x2="0" y2="1">
          <stop offset="0" stopColor={color} stopOpacity=".23"/><stop offset="1" stopColor={color} stopOpacity=".015"/>
        </linearGradient></defs>
        {mode==='line'?<>
          {rows.length>1&&<path d={line+' V100 H3Z'} fill="url(#area)"/>}
          <path d={line} fill="none" stroke={color} strokeWidth="3" vectorEffect="non-scaling-stroke"/>
        </>:points.map(([px,py],i)=><rect key={i} fill={color} x={px-26/rows.length} y={py}
          width={52/rows.length} height={100-py} rx=".48"/>)}
      </svg>
      {mode==='line' && points.map(([px,py],i)=><span className={'dot '+(focus===i?'active':'')} key={i} style={{top:py+'%',left:px+'%'}}/>)}
      {ticks.map(i=><span className={'tick t'+(rows.length===1?2:Math.round(i*6/(rows.length-1)))} key={i} style={{left:x(i)+'%'}}>{date(rows[i].date)}</span>)}
      {current && <div className="cross" style={{left:x(focus)+'%'}}><output className={focus>rows.length/2?'flip':''}>
        {date(current.date)}<b>{current[key]} {key==='total'?'registrations':title.toLowerCase()}</b></output></div>}
    </div>
  </section>;
}
function Mix({rows}) {
  const total=sum(rows,'total');
  let offset=0;
  const parts=roles.map(([key,name,,color])=>{
    const value=sum(rows,key), percent=total?value*100/total:0, start=offset;
    offset+=percent;
    return {key,name,color,start,percent,value};
  });
  return <section className="panel mix"><h2>Account mix</h2>
    <div className="ring">
      <svg viewBox="0 0 120 120" aria-hidden="true">{parts.filter(p=>p.value>0).map(p=>
        <circle key={p.key} cx="60" cy="60" r="50" pathLength="100" fill="none" strokeWidth="15" stroke={p.color}
          strokeDasharray={Math.max(p.percent/2,p.percent-.75)+' '+(100-Math.max(p.percent/2,p.percent-.75))} strokeDashoffset={-p.start}/>)}</svg>
      <strong>{fmt(total)}</strong><span>Registrations</span>
    </div>
    <div className="legend">{parts.map(p=><div key={p.key}><i style={{background:p.color}}/>{p.name}
      <b>{fmt(p.value)}</b><span>{p.percent.toFixed(1)}%</span></div>)}</div>
  </section>;
}
function Daily({rows,registration}) {
  const [page,setPage]=useState(0);
  const fields=registration ? [...roles,['total','Total']] : [['total','Registrations'],['trials','Trials'],['lessons','Lessons'],['jobs','Jobs']];
  const size=registration?10:5, pages=Math.ceil(rows.length/size);
  const list=rows.slice().reverse().slice(page*size,(page+1)*size);
  return <section className="panel daily">
    <div className="section-head"><h2>{registration?'Registrations by day':'Daily activity'}</h2>
      <div className="pager">{page+1} / {pages}
        <button aria-label="Previous page" title="Previous page" disabled={!page} onClick={()=>setPage(page-1)}><ChevronLeft size={16}/></button>
        <button aria-label="Next page" title="Next page" disabled={page>=pages-1} onClick={()=>setPage(page+1)}><ChevronRight size={16}/></button>
      </div>
    </div>
    <div className="scroll"><table className={registration?'registrations':''}>
      <thead><tr><th>Date</th>{fields.map(([id,name])=><th key={id}>{name}</th>)}</tr></thead>
      <tbody>{list.map(day=><tr key={day.date}><th>{date(day.date)}</th>
        {fields.map(([id])=><td key={id}>{day[id]}</td>)}</tr>)}</tbody>
    </table></div>
  </section>;
}
function Preferences({state,update,busy,open,children}) {
  return <section className="panel prefs">
    <div className="section-head"><h2>Registration alerts</h2>
      {open?<button className="link" onClick={open}>Manage <ArrowRight size={15}/></button>:<span className="muted">Preview only</span>}</div>
    {!children&&<div className="inbox"><Mail size={16}/>{state.owner?'registration-only@invalid':'founder@example.invalid'}</div>}
    {children || (state.owner && (state.verified?<div className="inbox"><ShieldCheck size={16}/>Test inbox verified</div>:
      <button className="primary" disabled={busy} onClick={()=>update('mailbox')}><ShieldCheck size={16}/>Verify test inbox</button>))}
    {roles.map(([id,name,Icon,color])=><div key={id} className="pref">
      <span className="tile" style={{'--tone':color}}><Icon size={18}/></span>{name}
      <button className="toggle" disabled={busy || (state.owner && !state.verified)} role="switch" aria-label={name+' alerts'}
        aria-checked={state.enabled[id]} onClick={()=>update('preferences',{role:id,enabled:!state.enabled[id]})}><span/></button>
    </div>)}
  </section>;
}
