"use client";

import {createContext, useContext} from "react";

export const catalogue = "/language-learning/languages";
export const Programme = createContext({
  code: "en", name: "English", direction: "ltr", framework: "CEFR",
  root: "/language-learning", apiRoot: "/english/",
});

export function useProgramme() {
  const context = useContext(Programme);
  const base = context.apiRoot + "study/";
  return {...context, base, academic: base + "academic/", english: context.code === "en"};
}
