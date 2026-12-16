import MyLessons from "@/components/english/MyLessons";
export default async function Page({params}:{params:Promise<{bookingId:string}>}){
  return <MyLessons prejoin bookingId={(await params).bookingId}/>;
}
