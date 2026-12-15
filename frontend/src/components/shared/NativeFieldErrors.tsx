"use client";

import {useEffect} from "react";

type Control = HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement;
const control = (target: EventTarget | null): target is Control =>
  target instanceof HTMLInputElement || target instanceof HTMLSelectElement || target instanceof HTMLTextAreaElement;

/** Mirror native validation in place. Leave focus, submit, noValidate and custom form errors alone. */
export function NativeFieldErrors() {
  useEffect(() => {
    const errors = new Map<Control, {message: HTMLElement; previous: string | null}>();
    let sequence = 0;
    function clear(field: Control) {
      const entry = errors.get(field);
      if (!entry) return;
      const ids = (field.getAttribute("aria-describedby") || "").split(/\s+/).filter(id => id && id !== entry.message.id);
      if (ids.length) field.setAttribute("aria-describedby", ids.join(" "));
      else field.removeAttribute("aria-describedby");
      if (entry.previous === null) field.removeAttribute("aria-invalid");
      else field.setAttribute("aria-invalid", entry.previous);
      entry.message.remove();
      errors.delete(field);
      if (!errors.size) observer.disconnect();
    }
    const observer = new MutationObserver(() => {
      for (const field of errors.keys()) if (!field.isConnected || !field.willValidate || field.validity.valid) clear(field);
    });
    function invalid(event: Event) {
      const field = event.target;
      if (!control(field) || field.form?.noValidate || !field.validationMessage) return;
      if (!errors.has(field)) {
        if (field.getAttribute("aria-invalid") === "true" && field.getAttribute("aria-describedby")) return;
        const message = document.createElement("span");
        message.className = "native-field-error";
        message.id = "tc-native-field-error-" + (++sequence);
        (field.closest("label") || field).after(message);
        errors.set(field, {message, previous: field.getAttribute("aria-invalid")});
        field.setAttribute("aria-describedby", [field.getAttribute("aria-describedby"), message.id].filter(Boolean).join(" "));
        field.setAttribute("aria-invalid", "true");
        observer.observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:["required","disabled","type"]});
      }
      errors.get(field)!.message.textContent = field.validationMessage;
    }
    function change(event: Event) {
      const field = event.target;
      if (!control(field) || !errors.has(field)) return;
      if (field.validity.valid) clear(field);
      else invalid(event);
    }
    function reset(event: Event) {
      for (const field of errors.keys()) if (field.form === event.target) clear(field);
    }
    document.addEventListener("invalid", invalid, true);
    document.addEventListener("input", change, true);
    document.addEventListener("change", change, true);
    document.addEventListener("reset", reset, true);
    return () => {
      document.removeEventListener("invalid", invalid, true);
      document.removeEventListener("input", change, true);
      document.removeEventListener("change", change, true);
      document.removeEventListener("reset", reset, true);
      for (const field of errors.keys()) clear(field);
      observer.disconnect();
    };
  }, []);
  return null;
}
