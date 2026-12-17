"use client";

import { useState, type ComponentProps, type ReactNode } from "react";
import Link from "next/link";
import { Eye, EyeOff, LockKeyhole, Mail, UserRound } from "lucide-react";
import { Brand } from "@/components/shared/Brand";
import { FieldMark, RequiredFieldsKey } from "@/components/shared/FieldMark";
import styles from "./auth.module.css";

type FieldProps = {
  label: string;
  error?: string;
  showKey?: boolean;
  input: ComponentProps<"input"> & { id: string };
};

export function AuthField({ label, error, input, showKey }: FieldProps) {
  const [visible, setVisible] = useState(false);
  const { id, type } = input;
  const password = type === "password";
  const Icon = password ? LockKeyhole : type === "email" ? Mail : UserRound;
  const toggle = (visible ? "Hide " : "Show ") + label.toLowerCase();
  return (
    <div className={styles.field}>
      <div className={styles.labelRow}>
        <label htmlFor={id}>{label}<FieldMark required /></label>
        {showKey && <RequiredFieldsKey />}
      </div>
      <div className={styles.control}>
        <Icon aria-hidden="true" />
        <input {...input} id={id} type={password && visible ? "text" : type}
          required aria-required="true" aria-invalid={!!error}
          aria-describedby={error ? id + "-error" : undefined} />
        {password && (
          <button type="button" aria-controls={id} aria-label={toggle} title={toggle}
            onClick={() => setVisible(!visible)}>
            {visible ? <EyeOff aria-hidden="true" /> : <Eye aria-hidden="true" />}
          </button>
        )}
      </div>
      {error && <p className={styles.invalid} id={id + "-error"} role="alert">{error}</p>}
    </div>
  );
}

export function AuthPanel({ title, subtitle, children, footer }: {
  title: string; subtitle?: string; children: ReactNode; footer?: ReactNode;
}) {
  return (
    <div className={styles.center}>
      <div className={styles.stack}>
        <Link href="/" className={styles.brand}><Brand /></Link>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
        <div className={styles.panel}>{children}</div>
        <p className={styles.foot}>{footer ?? <Link href="/login">Back to sign in</Link>}</p>
      </div>
    </div>
  );
}
