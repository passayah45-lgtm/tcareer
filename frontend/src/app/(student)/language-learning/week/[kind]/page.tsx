import {notFound} from "next/navigation";
import {StudyWeek} from "@/components/english/StudyWeek";

export default async function Page({params,searchParams}:{params:Promise<{kind:string}>;searchParams:Promise<{week?:string}>}){
 const {kind}=await params,{week}=await searchParams;
 if((kind!=="days"&&kind!=="activities"&&kind!=="reviews")||!week||!/^\d{4}-\d{2}-\d{2}$/.test(week))notFound();
 return <StudyWeek kind={kind} week={week}/>;
}
