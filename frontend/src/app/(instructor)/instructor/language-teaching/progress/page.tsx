import {LearningHistory} from "@/components/english/LearningHub";
export default async function Page({searchParams}:{searchParams:Promise<{view?:string;demo?:string;relationship?:string}>}){
  const p=await searchParams;
  return <LearningHistory teacher relationship={p.relationship} section={p.view} demo={p.demo==="1"}/>;
}

