import axios from "axios";
import api from "./client";

const root = "/english/";
export async function instructorProgress():Promise<string>{
  const result = (await api.get("/verification/my-status/")).data.data;
  const status = result?.data?.instructor?.status;
  if (result?.success !== true || typeof status !== "string") throw new Error("Verification unavailable");
  return status;
}
export async function requestInstructorReview(offerId:string){
  const result = (await api.post("/verification/submit/", {
    subject_type:"instructor", english_offer_id:offerId,
  })).data.data;
  if (result?.success !== true || result?.data?.status !== "submitted") throw new Error("Check verification status");
}
export type Options = {levels:string[];specializations:string[];specialization_labels:Record<string,string>;
  examinations:Record<string,string>;currencies:string[];timezones?:string[]};
export type OfferQuality = {language:string;completed:number;distribution:number[]};
export type Teacher = {equivalent?:{currency:string;amount:string|null;source:string|null;as_of:string|null};id:string;display_name:string;biography:string;qualifications:string;experience_years:number;
  rating?:{average:number;count:number}|null;quality?:OfferQuality;levels:string[];specializations:string[];exam_codes:string[];teaching_focus:string[];
  trial_minutes:number;price:string;currency:string;timezone:string};
export type Offer = Teacher & {state:string;revision:number;opted_in:boolean};
export type OwnerOffer = Teacher & {opted_in:boolean;edit_token:string;visible_to_learners:boolean;
  corrections?:{deadline:string|null;document_only:boolean;items:{area:string;instruction:string}[]};
  application_status:"private"|"received"|"needs_changes"|"updates_requested"|"ready_to_publish"|"published"|"unavailable"};
export type Draft = Omit<Teacher,"id"|"teaching_focus"> & {opted_in:boolean;edit_token?:string;resubmit_corrections?:boolean};
export type Attempt = {id:string;version:string;started_at:string;submitted_at:string|null;available:boolean;
  items?:{id:string;skill:string;prompt:string;options:string[]}[];result:null|{provisional_level:string;
    source:string;skills:Record<string,{status:string;correct?:number;total?:number}>}};

async function get<T>(path:string,ratings=false,prefix=root):Promise<T> { return (await api.get(prefix+path,{headers:ratings?{Accept:"application/json;ratings=1"}:undefined})).data.data; }
async function list<T>(path:string,signal?:AbortSignal,ratings=false,prefix=root):Promise<{rows:T[];count:number}> {
  const {data} = await api.get(prefix+path,{signal,headers:ratings?{Accept:"application/json;ratings=1"}:undefined});
  return {rows:data.data,count:data.meta.count};
}
export const options = (prefix=root) => get<Options>("options/",false,prefix);
export const teachers = (query:string,signal?:AbortSignal,prefix=root) => list<Teacher>("teachers/?"+query,signal,true,prefix);
export const teacher = (id:string,currency="") => get<Teacher>("teachers/"+encodeURIComponent(id)+"/"+(currency?"?display_currency="+encodeURIComponent(currency):""),true);
export const ownOffer = (prefix=root) => get<OwnerOffer|null>("teaching-offer/",false,prefix);
export const saveOffer = async (draft:Draft,prefix=root):Promise<OwnerOffer> => (await api.put(prefix+"teaching-offer/",draft)).data.data;
export const publishOffer = async (edit_token:string,prefix=root):Promise<OwnerOffer> =>
  (await api.post(prefix+"teaching-offer/publish/",{edit_token})).data.data;
export const attempts = (page:number) => list<Attempt>("placement/attempts/?page="+page);
export const attempt = (id:string) => get<Attempt>("placement/attempts/"+encodeURIComponent(id)+"/");
export const start = async (operation_key:string):Promise<Attempt> =>
  (await api.post(root+"placement/attempts/",{operation_key})).data.data;
export const submit = async (id:string,responses:Record<string,number>):Promise<Attempt> =>
  (await api.post(root+"placement/attempts/"+encodeURIComponent(id)+"/submit/",{responses})).data.data;

export type BankItem = {id:string;skill:string;prompt:string;options:string[];key:number};
export type Bank = {version:string;items:BankItem[];bands:{minimum:number;level:string}[];revision?:number};
export type Review = {own_draft?:boolean;id:string;version:string;state:string;revision:number;reviewer:string|null;reviewed_at:string|null;answer_key_approved:boolean};
export const reviewOffers=(p:number,prefix=root)=>list<Offer & {instructor_profile_id:string;rejection_reasons:Record<string,string>;correction_areas:Record<string,string>}>("reviews/offers/?page="+p,undefined,false,prefix);
export type CorrectionDecision={items:{area:string;instruction:string}[];deadline:string|null;confidential_note:string};
export const requestOfferChanges=(id:string,revision:number,details:CorrectionDecision,prefix=root)=>api.post(prefix+"reviews/offers/"+id+"/",{revision,decision:"request_changes",...details});
export const decideOffer=(id:string,revision:number,decision:string,reason?:string,prefix=root)=>api.post(prefix+"reviews/offers/"+id+"/",{revision,decision,reason});
export const reviewForms=(p:number)=>list<Review>("reviews/forms/?page="+p);
export const formDetail=(id:string)=>get<Review & Bank>("reviews/forms/"+id+"/");
export const saveBank=(bank:Bank,id?:string)=>id?api.put(root+"reviews/forms/"+id+"/",bank):api.post(root+"reviews/forms/",bank);
export const approveBank=(id:string,revision:number)=>api.post(root+"reviews/forms/"+id+"/",{revision,answer_key_approved:true});
export const retireBank=(id:string)=>api.delete(root+"reviews/forms/"+id+"/");

const rangeMessage="Maximum price must not be below minimum.";
function priceValidationHint(field:string,fields:Record<string,unknown>|undefined){
  const allowed="Select an available pricing currency: GNF or USD.";
  if(field==="currency"&&Array.isArray(fields?.currency)&&fields.currency.includes(allowed))return allowed;
  const hint=field==="currency"?"Choose a currency to compare prices.":field==="max_price"?rangeMessage:undefined;
  const messages=fields?.[field];
  return hint&&Array.isArray(messages)&&messages.includes(hint)?hint:undefined;
}

export function teacherSearchValidation(error:unknown){
  if(!axios.isAxiosError(error)||error.response?.status!==400)return null;
  const errors=error.response.data?.errors;
  if(errors?.code!=="validation_error")return null;
  const labels={q:"teacher search",level:"English level",specialization:"specialization",currency:"currency",
    min_price:"minimum trial price",max_price:"maximum trial price",timezone:"teacher timezone",
    min_rating:"minimum rating",min_experience:"experience in years",availability:"trial availability"};
  for(const [field,label] of Object.entries(labels)){
    if(!Object.hasOwn(errors.fields??{},field))continue;
    const hint=priceValidationHint(field,errors.fields);
    return {fields:hint===rangeMessage?["min_price","max_price"]:[field],
      message:hint??`Check the ${label} and search again.`};
  }
  return {fields:[],message:"Check your search filters and search again."};
}
