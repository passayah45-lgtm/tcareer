// The presenter and the SFU have the same process lifetime. Serialize changes to
// source permissions per room, including cleanup after lost signaling.
export function presentations(rpc) {
  const seats=new Map(), queues=new Map();
  function serial(room, fn) {
    const next=(queues.get(room)||Promise.resolve()).then(fn);
    const tail=next.catch(()=>{});
    queues.set(room,tail);
    void tail.then(()=>{if(queues.get(room)===tail)queues.delete(room);});
    return next;
  }
  const source=t=>t.source==="SCREEN_SHARE"||t.source===3;
  const permit=(room,identity,allow)=>rpc("UpdateParticipant",{room,identity,permission:{
    canPublish:true,canSubscribe:true,canPublishData:false,
    canPublishSources:["CAMERA","MICROPHONE",...(allow?["SCREEN_SHARE"]:[])]}},{room,roomAdmin:true});
  async function clear(room,seat) {
    seat.closing=true;
    try {
      const participant=await permit(room,seat.identity,false);
      if(participant.tracks?.some(source))return false;
    } catch(e){if(e.message!=="media-control-UpdateParticipant-404")throw e;}
    seats.delete(room);return true;
  }
  return {
    change:(room,identity,action)=>serial(room,async()=>{
      const seat=seats.get(room);
      if(action==="stop"){
        if(seat?.identity===identity)await clear(room,seat);
        return 204;
      }
      if(seat)return seat.identity===identity&&!seat.closing?204:409;
      const next={identity,created:Date.now(),seen:false,closing:false};
      seats.set(room,next);
      try{await permit(room,identity,true);return 204;}
      catch(e){next.closing=true;throw e;}
    }),
    async reconcile(){
      for(const room of seats.keys())await serial(room,async()=>{
        const seat=seats.get(room);if(!seat)return;
        let p;
        try{p=await rpc("GetParticipant",{room,identity:seat.identity},{room,roomAdmin:true});}
        catch(e){if(e.message!=="media-control-GetParticipant-404")throw e;seats.delete(room);return;}
        if(seat.closing||(!p.tracks?.some(source)&&(seat.seen||Date.now()-seat.created>20000)))await clear(room,seat);
        else if(p.tracks?.some(source))seat.seen=true;
      });
    }
  };
}
