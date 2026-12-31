// Private first-use entry. No sign-in, account recovery, or notice permission endpoints.
const {KeyRound, Fingerprint, CircleCheck, ShieldOff, LoaderCircle} = LucideReact;
const actions = ['Create first passkey','Verify first passkey','Create second passkey','Verify second passkey'];

async function ceremony(action, body, signal) {
  if (location.origin !== 'https://tcareerjobs.com' || !isSecureContext || top !== self) throw Error();
  const csrf = document.querySelector('meta[name="pair-csrf"]')?.content;
  if(!csrf) throw Error();
  const response = await fetch('/owner/first-pair/'+action, {
    method:'POST', mode:'same-origin', credentials:'same-origin', redirect:'error', cache:'no-store',
    headers:{'Content-Type':'application/json','X-CSRFToken':csrf},
    body:JSON.stringify(body), signal:AbortSignal.any([signal,AbortSignal.timeout(10000)])
  });
  if (!response.ok) throw Error();
  return response.json();
}

function PairSetup() {
  const end=4;
  const [step,setStep] = useState(0);
  const [busy,setBusy] = useState(false);
  const [stop,setStop] = useState('');
  const flight = useRef(null);
  const verified = useRef([]);
  const complete = step === end;
  const creating = step < 4 && step % 2 === 0;
  const Icon = busy ? LoaderCircle : creating ? KeyRound : Fingerprint;
  const supported = !!(window.PublicKeyCredential?.parseCreationOptionsFromJSON &&
    window.PublicKeyCredential?.parseRequestOptionsFromJSON && window.PublicKeyCredential?.prototype.toJSON);

  useEffect(()=>{
    const hide=()=>flight.current?.abort();
    const restore=e=>{if(e.persisted)setStop('This setup has expired.');};
    window.addEventListener('pagehide',hide);
    window.addEventListener('pageshow',restore);
    return ()=>{window.removeEventListener('pagehide',hide);window.removeEventListener('pageshow',restore);};
  },[]);

  function cancel(message) {
    flight.current?.abort();
    verified.current=[];
    setStop(message);
    ceremony('cancel',{step},new AbortController().signal).catch(()=>{});
  }

  async function next() {
    if (flight.current || stop || complete || !supported) return;
    const control = new AbortController();
    flight.current=control;
    setBusy(true);
    try {
      const doc=await ceremony('begin',{step},control.signal);
      const key=doc.publicKey;
      if(doc.step!==step || !key?.challenge)throw Error();
      const ids=verified.current;
      if (creating) {
        if(key.rp?.id!==location.hostname || key.authenticatorSelection?.userVerification!=='required' ||
            (key.excludeCredentials?.length??0)!==ids.length ||
            ids.some((id,i)=>key.excludeCredentials[i].id!==id))throw Error();
      } else if (key.rpId!==location.hostname || key.userVerification!=='required' ||
                 key.allowCredentials?.length!==1 ||
                 key.allowCredentials[0].id!==ids[ids.length-1]) throw Error();
      const publicKey=creating ? PublicKeyCredential.parseCreationOptionsFromJSON(key)
                               : PublicKeyCredential.parseRequestOptionsFromJSON(key);
      const signal=AbortSignal.any([control.signal,AbortSignal.timeout(110000)]);
      const reply=creating ? await navigator.credentials.create({publicKey,signal})
                           : await navigator.credentials.get({publicKey,signal});
      if (!reply || (creating ? ids.includes(reply.id) : !key.allowCredentials.some(c=>c.id===reply.id)))throw Error();
      const result=await ceremony('finish',{step,credential:reply.toJSON()},control.signal);
      if(result.step!==step+1 || result.complete!==(step+1===end) ||
         result.session!==false || result.delivery!==false)throw Error();
      control.signal.throwIfAborted();
      if(creating)ids.push(reply.id);
      if(result.complete)verified.current=[];
      setStep(result.step);
    } catch(e) {
      if(!control.signal.aborted)cancel(e.name==='NotAllowedError'?'Passkey request cancelled.':'Setup could not be verified.');
    } finally {flight.current=null;setBusy(false);}
  }

  return <>
    <header><div className="frame bar"><Brand/><span className="demo"><LockKeyhole size={15}/>Private enrollment</span></div></header>
    <main className="owner-entry pair">
      <div className="pair-label"><ShieldCheck size={18}/>Founder Control Center</div>
      <h1>{stop?'Setup stopped':complete?'Passkeys ready for review':'Set up founder passkeys'}</h1>
      <p>{complete?'Both passkeys were verified. Owner authorization is still required.':
        'Use two separate authenticators that you control.'}</p>
      {!supported || stop ? <div role="alert"><ShieldOff size={22}/>{stop || 'This browser does not support passkey setup.'}</div> :
        <><ol aria-label="Passkey progress" aria-live="polite">
          {['First passkey','Second passkey'].map((label,i)=>{
            const done=step>=2*i+2, active=!done&&step>=2*i;
            const State=done?CircleCheck:active&&!creating?Fingerprint:KeyRound;
            return <li key={label} className={done?'verified':''} aria-current={active?'step':undefined}>
              <State size={22}/><strong>{label}</strong>
              <span>{done?'Verified':active?(creating?'Ready':'Created'):'Pending'}</span>
            </li>;
          })}
        </ol>
        {!complete&&<div className="pair-buttons">
          <button className="primary" disabled={busy} onClick={next}><Icon size={18}/>{busy?'Waiting for passkey':actions[step]}</button>
          <button onClick={()=>cancel('Setup cancelled.')}>Cancel setup</button>
        </div>}</>}
      <footer><LockKeyhole size={15}/>Dashboard locked &middot; Gmail alerts off</footer>
    </main>
  </>;
}

ReactDOM.createRoot(document.getElementById('root')).render(<PairSetup/>);
