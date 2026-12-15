import api from "./client";

export const inboxPath = "/language-learning/messages";
export const threadPath = (id:string) => inboxPath + "/" + encodeURIComponent(id);
const root="/english/messages/";
const thread=(id:string)=>root+encodeURIComponent(id)+"/";
export const chatEnabled=async():Promise<boolean> => (await api.get(root+"availability/")).data.data.enabled;
export const openThread=async(id:string):Promise<string> =>
  (await api.post("/english/teachers/"+encodeURIComponent(id)+"/conversation/",{})).data.data.id;
type Conversation={id:string;name:string;unread:boolean;updated:string};
export async function conversations(page:number,signal:AbortSignal):Promise<{rows:Conversation[];count:number}> {
  const {data}=await api.get(root,{params:{page},signal});
  return {rows:data.data,count:data.meta.count};
}
type Thread={name:string;read:number;before:number|null;messages:{sequence:number;mine:boolean;at:string;body:string}[]};
export const history=async(id:string,before:number|null,signal:AbortSignal):Promise<Thread> =>
  (await api.get(thread(id),{params:{before},signal})).data.data;
export const sendText=(id:string,key:string,body:string)=>api.post(thread(id),{key,body});
export const markRead=(id:string,through:number)=>api.post(thread(id)+"read/",{through});
