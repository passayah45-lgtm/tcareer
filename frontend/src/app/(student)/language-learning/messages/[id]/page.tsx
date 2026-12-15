import EnglishMessages from "@/components/english/EnglishMessages";
export default async function Page({params}:{params:Promise<{id:string}>}){
  return <EnglishMessages id={(await params).id}/>;
}
