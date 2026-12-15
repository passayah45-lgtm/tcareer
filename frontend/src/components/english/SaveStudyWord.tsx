"use client";
import {useMutation} from "@tanstack/react-query";
import {BookMarked} from "lucide-react";
import api from "@/lib/api/client";
import {base} from "./StudyData";
import {Failure} from "./Shell";
import ui from "./WorkspaceUI.module.css";

export function SaveStudyWord({revision,index,origin="practice"}:{revision:string;index:number;origin?:"practice"|"attempt"}){
 const m=useMutation({mutationFn:()=>api.post(base+"development/import/",{origin,revision,index})});
 return <><button type="button" className={ui.action} disabled={m.isPending||m.isSuccess} onClick={()=>m.mutate()}><BookMarked size={16} aria-hidden/>{m.isSuccess?"In my vocabulary":"Add to my vocabulary"}</button><span role="status">{m.isPending?"Saving word...":""}</span>{m.isError&&<Failure error={m.error}/>}</>;
}
