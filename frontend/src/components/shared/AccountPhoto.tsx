"use client";

import {useQuery} from "@tanstack/react-query";
import {useState} from "react";
import Image from "next/image";
import api from "@/lib/api/client";
import {getInitials} from "@/lib/utils";
import type {User} from "@/types/user.types";
import styles from "./AccountPhoto.module.css";

export function AccountPhoto({user,size=32}:{user:User;size?:number}) {
  const [failed,setFailed]=useState("");
  const photo=useQuery({
    queryKey:["account-photo",user.id,user.photo_version],
    enabled:!!user.photo_version,
    staleTime:60000, retry:false,
    queryFn:async ({signal})=>{
      const res=await api.get<Blob>("/auth/me/photo/",{signal,responseType:"blob"});
      if(res.data.type!=="image/jpeg")throw Error("Photo unavailable");
      return new Promise<string>((resolve,reject)=>{
        const reader=new FileReader();
        reader.onload=()=>resolve(String(reader.result));
        reader.onerror=()=>reject(reader.error);
        reader.readAsDataURL(res.data);
      });
    },
  });
  const remote=/^https:\/\/(?:lh3\.googleusercontent\.com|[\w.-]+\.(?:amazonaws\.com|cloudfront\.net))\//i.test(user.avatar_url);
  const src=user.photo_version?photo.data:remote?user.avatar_url:null;
  return <span className={styles.avatar} aria-hidden style={{width:size,height:size,fontSize:Math.round(size*.36)}}>
    {src && src!==failed?<Image src={src} alt="" width={size} height={size} unoptimized referrerPolicy="no-referrer"
      onError={()=>setFailed(src)}/>:getInitials(user.full_name)}
  </span>;
}
