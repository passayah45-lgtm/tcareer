import Link from "next/link";
import DeviceCheck from "@/components/english/DeviceCheck";
import {Shell} from "@/components/english/Shell";

export default function DeviceCheckPage(){
  return <Shell role="student" title="Check my devices">
    <Link className="text-primary underline" href="/language-learning/lessons">Back to My Lessons</Link>
    <DeviceCheck/>
  </Shell>;
}
