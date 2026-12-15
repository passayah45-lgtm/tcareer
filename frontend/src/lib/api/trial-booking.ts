import {z} from "zod";
import api, {getAuthCsrfHeader} from "./client";

export type Selection = {offer:string; teacher:string; start:string; end:string; timezone:string; currency:string; terms:string};
const receipt=z.object({outcome:z.literal("confirmed"), teacher:z.string(), start:z.iso.datetime({offset:true}),
  end:z.iso.datetime({offset:true}), timezone:z.string(), minutes:z.number().int(), currency:z.enum(["USD","GNF"]),price:z.string()});
const outcome=z.union([receipt,z.object({outcome:z.enum(["slot_taken","terms_changed","unavailable"])})]);
export type Receipt=z.infer<typeof receipt>;
const url=(key:string)=>"/english/trial-bookings/requests/"+encodeURIComponent(key)+"/";
export async function confirmTrial(key:string, selection:Selection){
  return receipt.parse((await api.post(url(key),selection,{headers:getAuthCsrfHeader()})).data.data);
}
export async function checkTrial(key:string){
  return outcome.parse((await api.get(url(key))).data.data);
}
