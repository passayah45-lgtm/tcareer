import {AcademicMaterial} from "@/components/english/AcademicLibrary";
export default async function Page({params}:{params:Promise<{id:string}>}){return <AcademicMaterial initial={(await params).id}/>}
