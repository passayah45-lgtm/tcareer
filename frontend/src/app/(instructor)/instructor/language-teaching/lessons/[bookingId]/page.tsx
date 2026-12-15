import MyLessons from "@/components/english/MyLessons";

export default async function Page({params}:{params:Promise<{bookingId:string}>}) {
  return <MyLessons teacher bookingId={(await params).bookingId}/>;
}
