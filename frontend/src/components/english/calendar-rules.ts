import type {Calendar,WindowPair} from "@/lib/api/teacher-calendar";

export const days = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"];
export const clock = (m:number) => m<0?"":String(Math.floor((m%1440)/60)).padStart(2,"0")+":"+String(m%60).padStart(2,"0");
export const minutes = (time:string) => time ? Number(time.slice(0,2))*60+Number(time.slice(3)) : -1;
export function localHours(weekly:WindowPair[][], index:number):WindowPair[] {
  const intervals:WindowPair[] = [];
  for(const [a,b] of weekly[index]) if(a>=0 && b>=0 && a!==b) intervals.push([a,b<a?1440:b]);
  for(const [a,b] of weekly[(index+6)%7]) if(b>0 && b<a) intervals.push([0,b]);
  return intervals.sort((x,y)=>x[0]-y[0]);
}
export function checkRules(d:Calendar):string {
  if(!d.timezone) return "Choose a teaching timezone.";
  if(!Number.isInteger(d.notice_hours)||d.notice_hours<0||d.notice_hours>d.horizon_days*24) return "Enter minimum notice as whole hours between 0 and "+d.horizon_days*24+".";
  const groups=[...d.weekly,...d.overrides.map(x=>x.windows)];
  if(groups.some(v=>v.some(([a,b])=>a<0 || b<0 || a===b))) return "Give each window a different start and end time.";
  if(d.overrides.some(v=>v.windows.some(([a,b])=>b<a))) return "For overnight exceptions, enter hours up to midnight and add the remaining hours on the following date.";
  const normalized=[...days.map((_,i)=>localHours(d.weekly,i)),...d.overrides.map(v=>[...v.windows].sort((a,b)=>a[0]-b[0]))];
  if(normalized.some(v=>v.some((w,i)=>i>0 && v[i-1][1]>w[0]))) return "Teaching windows overlap. Check both the selected day and any overnight hours.";
  if(normalized.some(v=>v.length>16)||normalized.reduce((n,v)=>n+v.length,0)>256) return "Reduce the number of teaching windows.";
  return "";
}
