import {PracticeAttempt} from "@/components/english/StudyPractice";
export default async function Page({params}:{params:Promise<{id:string}>}){return <PracticeAttempt id={(await params).id}/>}
