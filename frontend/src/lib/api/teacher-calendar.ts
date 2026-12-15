import api from "./client";
import {z} from "zod";

export type WindowPair = [number, number];
export type ExceptionDay = {date:string; windows:WindowPair[]};
export type Calendar = {
  timezone:string; active:boolean; notice_hours:number; cutoff_hours:number; horizon_days:number;
  weekly:WindowPair[][]; overrides:ExceptionDay[]; edit_token:string;
};
export type Preview = {start:string; timezone:string; state:"inactive"|"empty"|"available"|"ineligible"; slots:{start:string;end:string}[]};
const own = "/english/teaching-calendar/";
export async function readCalendar():Promise<Calendar> { return (await api.get(own)).data.data; }
export async function saveCalendar({timezone,active,notice_hours,weekly,overrides,edit_token}:Calendar, confirmed:boolean):Promise<Calendar> {
  return (await api.put(own,{timezone,active,notice_hours,weekly,overrides,edit_token,timezone_confirmed:confirmed})).data.data;
}
export async function preview(start?:string):Promise<Preview> {
  return (await api.get(own+"preview/", {params:{start,days:7}})).data.data;
}

const slot=z.object({start:z.iso.datetime({offset:true}),end:z.iso.datetime({offset:true})});
const scheduleWeek=z.object({trial:z.enum(["free","paid"]),terms:z.string().regex(/^[0-9a-f]{64}$/).optional(),days:z.array(z.object({date:z.iso.date(),slots:z.array(slot)})).max(7),has_next:z.boolean()});
export type ScheduleWeek=z.infer<typeof scheduleWeek>;
export async function publicAvailability(id:string,week:number,timezone:string,signal?:AbortSignal):Promise<ScheduleWeek>{
  return scheduleWeek.parse((await api.get("/english/teachers/"+encodeURIComponent(id)+"/availability/",{params:{week,timezone},signal})).data.data);
}
