"use client";
import {useProgramme} from "./Programme";
import Link from "next/link";
import {usePathname,useRouter} from "next/navigation";
import {useRef} from "react";
import {BookOpen,CalendarDays,ChevronDown,ClipboardCheck,Compass,GraduationCap,History,LayoutDashboard,ListChecks,NotebookPen,PanelTop,Settings2,Star,Users,Waypoints,type LucideIcon} from "lucide-react";
import {useAuthStore} from "@/stores/auth.store";
import {activeWorkspace} from "@/lib/auth/workspace-contract";
import {useWorkspaceDirectory} from "@/lib/auth/workspaces";
import {InboxLink} from "./ChatActions";
import s from "./WorkspaceUI.module.css";
const L="/language-learning",T="/instructor/language-teaching";
type Item=[string,string,LucideIcon];
export function EnglishNav(){
 const path=usePathname(),user=useAuthStore(v=>v.user),ref=useRef<HTMLDetailsElement>(null);
 const directory=useWorkspaceDirectory(),router=useRouter();
 const nav=directory.isError?undefined:directory.data?.navigation;
 const active=activeWorkspace(path,nav);
 const programme=useProgramme();
 const teacher=active?.name==="Language teaching",base=teacher?T:L;
 const top:Item[]=teacher?[[T+"/dashboard","Teaching dashboard",LayoutDashboard],[T+"/lessons","Lessons",CalendarDays],[T+"/preparation","Preparation",NotebookPen],[T+"/availability","Availability",CalendarDays]]:
 [[L,"English learning",GraduationCap],[L+"/teachers","Find a teacher",Users],[L+"/placement",path===L?"English placement":"Placement",ClipboardCheck],[L+"/placement/history",path===L?"My placement results":"My results",ListChecks]];
 const more:Item[]=teacher?[[T,"Teaching offer",PanelTop],[T+"/reviews","Teacher reviews",Star],[T+"/progress","Teaching records",History]]:
 [[L+"/courses","English courses",BookOpen],[L+"/practice","Independent practice",NotebookPen],...(nav?.language_learner?[[L+"/dashboard","Lesson dashboard",LayoutDashboard],[L+"/lessons","My lessons",CalendarDays],[L+"/plan","Learning plan",Waypoints],[L+"/continue","Continue learning",Compass],[L+"/practice/history","Practice history",History],[L+"/progress","Learning records",History],[L+"/reviews","Teacher reviews",Star]] as Item[]:[])];
 if(process.env.NEXT_PUBLIC_L10_DEMO==="1"&&(teacher||nav?.language_learner))more.push([base+"/packages",teacher?"Regular lesson offers":"My lesson packages",BookOpen]);
 if(user)more.push(["/settings/notifications","Notifications",Settings2]);
 more.unshift([L+"/languages","Learning languages",Compass]);
 if(!teacher){
   if(nav?.certification)more.push(["/certificates","My certificates",GraduationCap]);
   more.push([L+"/career-english","Career English",Compass]);
   if(user)more.push([L+"/curriculum","Curriculum and resources",BookOpen]);
 }
 const items=(links:Item[])=>links.map(([href,label,Icon])=><Link key={href} href={href} aria-current={path===href?"page":undefined} onClick={()=>{if(ref.current)ref.current.open=false}}><Icon size={17} aria-hidden/>{label}</Link>);
 const tabs=(name:string,rows:Item[])=><nav aria-label={name} className={s.nav}><div className={s.tabs}>{items(rows)}</div></nav>;
 if(active?.name==="Academic publishing" || active?.name==="Professional categories"){
   const rows:Item[]=[];
   const destinations:Item[]=[];
   if(nav?.links["Academic publishing"])destinations.push([L+"/academic","English publishing",BookOpen]);
   for(const [code,scope] of Object.entries(nav?.languages??{})){
     const root=L+"/languages/"+code;
     if(code!=="en")destinations.push([root+"/academic",scope.name+" publishing",BookOpen]);
     if(scope.review)destinations.push([root+"/review",scope.name+" offer review",ClipboardCheck]);
   }
   if(nav?.manage_languages)rows.push([L+"/languages/manage","Manage languages",Settings2]);
   if(nav?.certification_desk)rows.push([L+"/academic/certification","Certification",GraduationCap]);
   if(nav?.links["Professional categories"])rows.push([L+"/career-english/manage","Professional categories",Compass]);
   return <div className="flex flex-wrap items-end gap-4">
     {destinations.length>0&&<label className="text-sm font-medium">Academic editorial workspace
      <select className="mt-1 block rounded border bg-background p-2" value={destinations.find(([url])=>url===path)?.[0]??""}
       onChange={e=>{if(destinations.some(([url])=>url===e.target.value))router.push(e.target.value)}}>
       <option value="" disabled>Choose workspace</option>{destinations.map(([url,label])=><option key={url} value={url}>{label}</option>)}</select></label>}
     {tabs("Academic tools",rows)}</div>;
 }
 if(active?.name==="Academic review" || active?.name==="Review moderation")return null;
 if(teacher && !programme.english)return tabs("Language teaching",[[L+"/languages","Teaching languages",Compass],[programme.root+"/offer",programme.name+" teaching offer",PanelTop]]);
 if(user && !teacher && !nav?.language_learner)return tabs("Language catalogue",[[L+"/languages","All languages",Compass],[programme.root+"/teachers","Teachers",Users]]);
 if(!programme.english)return <nav aria-label="Language learning" className={s.nav}><div className={s.tabs}>{items([[L+"/languages","All languages",Compass],[programme.root,programme.name,BookOpen],...(nav?.language_learner?[[programme.root+"/practice/history","Practice history",History] as Item]:[])])}</div></nav>;
 return <nav aria-label="English learning" className={s.nav}><div className={s.tabs}>{items(top)}</div><details ref={ref} className={s.menu} onKeyDown={e=>{if(e.key==="Escape"&&ref.current?.open){ref.current.open=false;ref.current.querySelector("summary")?.focus()}}} onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget)&&ref.current)ref.current.open=false}}>
 <summary aria-label={teacher?"More teaching tools":"More English learning tools"}>{more.find(([url])=>url===path)?.[1]??(base===T?"Teaching tools":"Study tools")}<ChevronDown size={15} aria-hidden/></summary><div>{items(more)}{user&&<InboxLink/>}</div></details></nav>
}
