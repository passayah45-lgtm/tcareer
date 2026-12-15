import {BriefcaseBusiness,MessagesSquare,Monitor,ChartColumn,Stethoscope,Pickaxe,Wrench,Landmark,Hotel,Plane,GraduationCap,Sprout,Truck,Scale,Lightbulb} from "lucide-react";
const icons={briefcase:BriefcaseBusiness,speech:MessagesSquare,computer:Monitor,chart:ChartColumn,medical:Stethoscope,mining:Pickaxe,tools:Wrench,bank:Landmark,hotel:Hotel,plane:Plane,education:GraduationCap,sprout:Sprout,truck:Truck,law:Scale,idea:Lightbulb};
export const iconLabels:Record<keyof typeof icons,string>={briefcase:"Briefcase",speech:"Conversation",computer:"Computer",chart:"Data chart",medical:"Stethoscope",mining:"Pickaxe",tools:"Tools",bank:"Bank",hotel:"Hotel",plane:"Airplane",education:"Graduation cap",sprout:"Seedling",truck:"Truck",law:"Scales",idea:"Light bulb"};
export function SubjectIcon({name}:{name?:string}){
 const Icon=icons[name as keyof typeof icons]??BriefcaseBusiness;
 return <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary"><Icon size={21} aria-hidden/></span>;
}
