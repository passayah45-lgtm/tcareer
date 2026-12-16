import {StudyCatalogue} from "@/components/english/StudyPractice";
export default async function Page({searchParams}:{searchParams:Promise<{category?:string;level?:string}>}){
 const {category,level}=await searchParams;
 return <StudyCatalogue mode="practice" category={category} level={level}/>
}
