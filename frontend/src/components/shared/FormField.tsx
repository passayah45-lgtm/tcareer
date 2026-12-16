import { cloneElement, useId, type ReactElement, type ReactNode } from "react";

import {FieldMark} from "./FieldMark";

/** A single native control and its visible caption; preserve any caller-supplied id. */
export function FormField({ label, children, className = "" }: {
  label: ReactNode;
  children: ReactElement<{ id?: string; required?: boolean; "aria-required"?: boolean | "true" | "false" }>;
  className?: string;
}) {
  const generated = useId();
  const id = children.props.id || generated;
  const declared = children.props.required ?? children.props["aria-required"];
  return (
    <div className={`grid min-w-0 content-start gap-1 text-sm ${className}`}>
      <label htmlFor={id} className="font-medium text-foreground">{label}{declared !== undefined && <FieldMark required={declared === true || declared === "true"}/>}</label>
      {cloneElement(children, { id })}
    </div>
  );
}
