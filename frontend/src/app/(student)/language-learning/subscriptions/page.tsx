import {notFound} from "next/navigation";
import {SubscriptionWorkspace} from "@/components/english/SubscriptionWorkspace";

export default function Page(){
  if(process.env.NEXT_PUBLIC_L10_DEMO!=="1")notFound();
  return <SubscriptionWorkspace/>;
}
