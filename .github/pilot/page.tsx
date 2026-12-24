"use client";

import {useState} from "react";
import {Brand} from "@/components/shared/Brand";
import {AnimatedTCareerLogo} from "./(auth)/login/AnimatedTCareerLogo";
import {GoogleRoleDialog} from "./(auth)/login/GoogleRoleDialog";
import {registrationRoles} from "./(auth)/RegistrationRoles";
import CommissionPreview from "@/components/english/CommissionPreview";
import styles from "./(auth)/auth.module.css";

export default function Review() {
  const [open,setOpen] = useState(false);
  const [selected,setSelected] = useState("");
  return <main className={styles.canvas}>
    <div className={styles.login}>
      <a className={styles.brand} href="/"><Brand /></a>
      <div className={styles.intro}>
        <div className={styles.photo}><AnimatedTCareerLogo /></div>
        <h2>Learn today. Build tomorrow.</h2>
        <p>Develop your skills, learn languages and connect with career opportunities.</p>
      </div>
      <section className={styles.signIn}>
        <h1>Welcome back</h1>
        <p>Private preview. No account or payment will be created.</p>
        <button className={styles.primary} type="button" onClick={()=>{setSelected("");setOpen(true);}}>
          Preview Google role selection
        </button>
        {open && <GoogleRoleDialog busy={false} error="" onCancel={()=>setOpen(false)}
          onContinue={value=>{
            setSelected(registrationRoles.find(item=>item.value===value)!.label);
            setOpen(false);
          }} />}
        <p role="status">{selected && selected+" selected"}</p>
        <CommissionPreview />
      </section>
    </div>
  </main>;
}
