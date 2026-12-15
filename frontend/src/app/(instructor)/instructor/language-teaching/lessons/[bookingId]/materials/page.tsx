import SavedMaterials from "@/components/english/SavedMaterials";
export default async function Page({params}:{params:Promise<{bookingId:string}>}){
  return <SavedMaterials teacher id={(await params).bookingId}/>;
}
