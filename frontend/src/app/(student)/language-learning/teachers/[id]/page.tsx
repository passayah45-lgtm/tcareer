import {TeacherDetail} from "@/components/english/TeacherDetail";
export default async function Page({params}:{params:Promise<{id:string}>}) {
  return <TeacherDetail id={(await params).id}/>;
}
