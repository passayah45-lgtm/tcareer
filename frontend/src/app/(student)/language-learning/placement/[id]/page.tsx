import {AttemptPage} from "@/components/english/Placement";
export default async function Page({params}:{params:Promise<{id:string}>}){return <AttemptPage id={(await params).id}/>;}
