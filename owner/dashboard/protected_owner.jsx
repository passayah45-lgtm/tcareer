// Separate build entry. No demo API, storage tokens or client-selected recipients.
const reporting = 'reporting/';
async function ownerRequest(path, body) {
  if (!isSecureContext || location.protocol!=='https:' || self!==top) throw Error();
  const options={credentials:'same-origin',mode:'same-origin',redirect:'error',
    cache:'no-store',referrerPolicy:'no-referrer',signal:AbortSignal.timeout(35000)};
  if(body) {
    const csrf=document.cookie.split('; ').find(s=>s.startsWith('__Host-tc-owner-csrf='))?.split('=')[1];
    if(!csrf) throw Error();
    Object.assign(options,{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':csrf},
      body:JSON.stringify(body)});
  }
  const response=await fetch('/owner/'+path,options);
  if(!response.ok) throw Error();
  return response.json();
}

async function signOwner(publicKey, exclude) {
  const options=PublicKeyCredential.parseRequestOptionsFromJSON(publicKey);
  if(options.userVerification!=='required' || options.allowCredentials?.length!==2)throw Error();
  if(exclude) {
    options.allowCredentials=options.allowCredentials.filter((_,i)=>publicKey.allowCredentials[i].id!==exclude);
    if(options.allowCredentials.length!==1)throw Error();
  }
  const result=await navigator.credentials.get({publicKey:options});
  return result.toJSON();
}

function OwnerAccess() {
  const [state,setState]=useState(null), [ticket,setTicket]=useState(null), [enroll,setEnroll]=useState(null);
  const [pending,setPending]=useState(null), [busy,setBusy]=useState(true), [error,setError]=useState('');
  const [view,setView]=useState(0), [period,setPeriod]=useState(14);
  const inFlight=useRef(false);
  function close() {
    setState(null);setTicket(null);setEnroll(null);setPending(null);setView(0);
  }
  async function refresh() {
    const report=await ownerRequest(reporting+'dashboard');
    if(!report.days?.length || roles.some(([key])=>typeof report.enabled?.[key]!=='boolean'))throw Error();
    setState({...report,owner:true});
  }
  async function run(action, initial=false) {
    if(inFlight.current)return;
    inFlight.current=true;setBusy(true);setError('');
    try {await action();}
    catch(e) {
      if(e.name==='NotAllowedError')setError('Passkey cancelled or unavailable.');
      else {
        close();
        if(!initial)setError('Access or change not confirmed. Check your session before trying again.');
      }
    } finally {inFlight.current=false;setBusy(false);}
  }
  useEffect(()=>{
    run(refresh,true);
    const restore=e=>{if(e.persisted)location.reload();};
    window.addEventListener('pageshow',restore);
    return ()=>window.removeEventListener('pageshow',restore);
  },[]);
  useEffect(()=>{
    if(!state)return;
    const check=()=>{if(!document.hidden)run(refresh);};
    const timer=setInterval(check,30000);
    document.addEventListener('visibilitychange',check);
    return ()=>{clearInterval(timer);document.removeEventListener('visibilitychange',check);};
  },[!!state]);
  async function pair() {
    await ownerRequest('admission/csrf');
    const next=await ownerRequest('admission/request',{});
    if(!['enrollment','reporting'].includes(next.purpose))throw Error();
    setTicket(next);
  }
  async function connect(signature) {
    const first=await signOwner(enroll.publicKey);
    const second=await signOwner(enroll.publicKey,first.id);
    const data=await ownerRequest('enrollment/devices',{assertions:[first,second],confirmation:signature});
    const url=new URL(data.authorization);
    if(url.origin!=='https://github.com'||url.pathname!=='/login/oauth/authorize'||
       url.username||url.password||url.hash||url.searchParams.get('code_challenge_method')!=='S256')throw Error();
    location.assign(url.href);
  }
  async function authorize(operation) {
    const {reference,publicKey}=await ownerRequest(reporting+'start',{operation});
    const assertion=await signOwner(publicKey);
    if(operation==='mailbox'){
      const result=await ownerRequest(reporting+'mailbox/send',{reference,assertion});
      if(result.accepted!==true)throw Error();
      setPending(reference);
      return;
    }
    const result=await ownerRequest(reporting+'finish',{operation,reference,assertion,receipt:null});
    if(result.confirmed!==operation)throw Error();
    setTicket(null);
    await refresh();
  }
  async function verify(code) {
    const result=await ownerRequest(reporting+'mailbox/confirm',{reference:pending,code});
    if(!result.verified || result.subscribed!==false)throw Error();
    setPending(null);
    await refresh();
  }
  function submit(e,action) {
    e.preventDefault();
    const value=e.currentTarget.elements.proof.value.trim();
    e.currentTarget.reset();
    run(()=>action(value));
  }
  const warning=error&&<p role="alert" className="error">{error}</p>;
  const badge=<span className="demo"><FlaskConical size={15}/>Local only</span>;
  if(!state)return <>
    <header><div className="frame bar"><Brand/>{badge}</div></header>
    <main className="owner-entry secure-owner">
      <h1>Founder Control Center</h1>
      <p>Registration reporting and Gmail alerts</p>
      {warning}
      {!ticket?<button className="primary" disabled={busy} onClick={()=>run(pair)}>
        <LockKeyhole size={17}/>Pair this browser</button>:<>
        <h2>{ticket.purpose==='reporting'?'Reporting access':'Owner enrollment'}</h2>
        {!enroll?<><label>Browser candidate<code>{ticket.candidate}</code></label>
          <label>Pairing reference<code>{ticket.reference}</code></label>
          {ticket.purpose==='reporting'?<button className="primary" disabled={busy}
            onClick={()=>run(()=>authorize('login'))}>Sign in with passkey</button>:
            <button className="primary" disabled={busy}
              onClick={()=>run(async()=>setEnroll(await ownerRequest('enrollment/start',{})))}>Start enrollment</button>}
        </>:<form onSubmit={e=>submit(e,connect)}>
          <label>Enrollment reference<code>{enroll.reference}</code></label>
          <details><summary>Deployment ticket</summary><code>{JSON.stringify(enroll.ticket)}</code></details>
          <label>Deployment confirmation<input name="proof" required autoComplete="off" pattern="[0-9a-f]{128}" maxLength={128}/></label>
          <button className="primary" disabled={busy}>Verify both passkeys and continue to GitHub</button>
        </form>}
        <button disabled={busy} onClick={close}>Cancel</button>
      </>}
      <footer><ShieldCheck size={16}/>Protected session &middot; Live email off</footer>
    </main></>;
  const rows=state.days.slice(-period), prior=state.days.slice(-period*2,-period);
  const prefs=<Preferences state={state} busy={busy||!!pending}
      update={(_,edit)=>run(()=>authorize((edit.enabled?'on:':'off:')+edit.role))}
      open={view===2?null:()=>setView(2)}>
    {state.verified?<div className="inbox"><ShieldCheck size={16}/>Gmail verified</div>:
      pending?<form className="secure-owner" onSubmit={e=>submit(e,verify)}>
        <label>Inbox reference<code>{pending}</code></label>
        <label>Verification code<input name="proof" pattern="[0-9a-f]{16}" autoComplete="off"
          autoCapitalize="none" spellCheck={false} maxLength={16} required/></label>
        <button className="primary" disabled={busy}>Confirm inbox</button>
        <button type="button" disabled={busy} onClick={()=>setPending(null)}>Cancel</button>
      </form>:<button className="primary" disabled={busy} onClick={()=>run(()=>authorize('mailbox'))}>
        <Mail size={16}/>Verify Gmail</button>}
  </Preferences>;
  return <>
    <header><div className="frame bar"><Brand/>
      <nav aria-label="Founder views">{views.map(([label,Icon],i)=>
        <button key={label} aria-current={view===i?'page':undefined} onClick={()=>setView(i)}><Icon size={17}/>{label}</button>)}</nav>
      <div className="account">{badge}<button aria-label="Sign out" title="Sign out" disabled={busy}
        onClick={()=>run(async()=>{await ownerRequest(reporting+'logout',{});close();})}><LogOut size={19}/></button></div>
    </div></header>
    <main className="frame">
      <div className="heading"><div><h1>{view?views[view][0]:'Founder Control Center'}</h1>
        <p>{view===2?'Registration preferences only. Live delivery off.':date(rows[0].date,true)+' to '+date(rows.at(-1).date,true)+' (IST)'}</p></div>
        {view!==2&&state.days.length>7&&<Dropdown icon={CalendarDays} title="Date range" value={period}
          options={[7,14,30].map(n=>[n,'Last '+n+' days'])} change={n=>setPeriod(+n)}/>}
      </div>
      {warning}
      {view===2?<div className="owner-mail">{prefs}</div>:<>
        {!view&&<div className="metrics">{[metrics[0],...roles].map(metric=><Metric key={metric[0]} {...{metric,rows,prior}}/>)}</div>}
        <div className="columns"><Trend key={period} rows={rows}/><Mix rows={rows}/></div>
        <div className={view?'':'columns'}><Daily key={period+'-'+view} rows={rows} registration/>{!view&&prefs}</div>
      </>}
      <footer><ShieldCheck size={16}/>Local reporting &middot; Live email off</footer>
    </main>
  </>;
}
ReactDOM.createRoot(document.getElementById('root')).render(<OwnerAccess/>);
