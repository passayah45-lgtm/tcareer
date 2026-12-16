// Run via stdin inside the local guard container. Output counts only.
import {createHmac} from "node:crypto";
const encode=value=>Buffer.from(JSON.stringify(value)).toString("base64url");
const claims={iss:"tcareer-local",exp:Math.floor(Date.now()/1000)+15,video:{roomList:true}};
const data=encode({alg:"HS256",typ:"JWT"})+"."+encode(claims);
const token=data+"."+createHmac("sha256",process.env.CLASSROOM_SECRET).update(data).digest("base64url");
const response=await fetch("http://127.0.0.1:7880/twirp/livekit.RoomService/ListRooms",{
  method:"POST",headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},
  body:"{}",signal:AbortSignal.timeout(2500)
});
if(!response.ok)throw Error("Could not verify the local SFU inventory");
const result=await response.json();
if(!Array.isArray(result.rooms))throw Error("Unexpected local SFU inventory");
console.log("SFU rooms:",result.rooms.length,"participants:",result.rooms.reduce((n,r)=>n+(r.num_participants??r.numParticipants??0),0));
if(result.rooms.length)process.exitCode=3;
