import {CareerEnglish} from "@/components/english/CareerEnglish";
export default async function Page({params}:{params:Promise<{id:string}>}){return <CareerEnglish id={(await params).id}/>}
