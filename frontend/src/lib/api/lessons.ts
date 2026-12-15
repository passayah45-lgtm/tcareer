import api,{getAuthCsrfHeader} from "./client";
export type Lesson={id:string;participant:string;teacher_name:string|null;learner_name:string|null;local_review?:boolean;entry_state:"open"|"upcoming"|"ended"|"unavailable"|"wrap_up";start:string;end:string;minutes:number;timezone:string;status:string;pending:boolean;classroom_open?:boolean;returning?:boolean;classroom_until?:string;server_now?:string};
export type Detail=Lesson & {next_lesson?:string|null;classroom_open?:boolean;participant_name:string|null;offer:string;edit_token:string;original_start:string;can_cancel:boolean;urgent_required:boolean;can_propose:boolean;
  continuation?:null|{language:string;code:string;directory:string|null;profile:string|null;feedback:boolean;homework:boolean;demo_packages?:boolean};
  proposal:null|{id:string;start:string;end:string;expires:string;reason:string;can_decide:boolean};
  activity:{kind:string;at:string;by:string;actor_name:string|null;previous:string;proposed:string|null}[]};
export type Command={action:"cancel"|"propose"|"accept"|"decline";reason?:string;start?:string;proposal?:string;urgent?:boolean};
const root="/english/lessons/";
export async function lessons(view:string,sort:string,page:number){
  const {data}=await api.get(root,{params:{view,sort,page}});
  return {rows:data.data as Lesson[],count:data.meta.count as number};
}
export async function lesson(id:string):Promise<Detail>{return (await api.get(root+id+"/")).data.data;}
export type PrepNote={body:string;token:string|null};
export async function readNote(id:string):Promise<PrepNote>{return (await api.get(root+id+"/preparation/")).data.data;}
export async function writeNote(id:string,note:PrepNote):Promise<PrepNote>{return (await api.put(root+id+"/preparation/",note,{headers:getAuthCsrfHeader()})).data.data;}
export async function changeLesson(id:string,edit_token:string,key:string,command:Command){
  await api.post(root+id+"/actions/",{...command,edit_token,key},{headers:getAuthCsrfHeader()});
}
