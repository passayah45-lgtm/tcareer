import {notFound} from "next/navigation";
import {PackageWorkspace} from "@/components/english/PackageWorkspace";

export default function Page(){
  if(process.env.NEXT_PUBLIC_L10_DEMO!=="1")notFound();
  return <PackageWorkspace/>;
}
