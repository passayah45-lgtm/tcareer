import type {Shared} from "../LessonChatFiles";

export const kinds = {flashcards:"Vocabulary flashcards", quiz:"Interactive quiz", grammar:"Grammar exercise", reading:"Reading comprehension", speaking:"Speaking practice"};
export const formats = {choice:"Multiple choice", multi:"Select multiple answers", boolean:"True or false", short:"Short answer", blank:"Fill in the blank", correction:"Sentence correction", construction:"Sentence construction"};
export type Answer = string | string[];
export type Kind = keyof typeof kinds;
export type Format = keyof typeof formats;
export type Card = {word:string; definition:string; example:string; pronunciation:string};
export type Question = {kind:Format; prompt:string; choices:string[]; expected?:string[]; explanation?:string; ignore_case?:boolean; normalize_spaces?:boolean};
export type Content = {cards?:Card[]; questions?:Question[]; passage_title?:string; passage?:string; vocabulary?:string; topic?:string; expressions?:string; duration_minutes?:number|null; criteria?:string};
export type Definition = {kind:Kind; title:string; instructions:string; reveal?:"manual"|"on_end"; content:Content};
export type Activity = Definition & {id:string; revision:number; page:number; state:"draft"|"active"|"completed"; released:boolean;
  response:null|{answers:Answer[]; media:Shared|null}; grade?:{submitted:number; correct:number; incorrect:number; possible:number; results:(boolean|null)[]};
  feedback?:string; reviewed:boolean};
export type Snapshot = {version:number; activities:Activity[]; media:Shared[]; room:string};
export type EditorDraft = {source?:Activity;initial:Definition;value:Definition;client:string};
export const card=():Card=>({word:"",definition:"",example:"",pronunciation:""});
export function question(kind:Format):Question {
  return {kind,prompt:"",choices:kind==="choice"||kind==="multi"?["",""]:kind==="boolean"?["True","False"]:[],
    expected:kind==="boolean"?["True"]:[],explanation:"",ignore_case:true,normalize_spaces:true};
}
export function empty(kind:Kind):Definition {
  return {kind,title:"",instructions:"",reveal:"manual",content:kind==="flashcards"?{cards:[card()]}:kind==="speaking"?
    {topic:"",expressions:"",duration_minutes:2,criteria:""}:{questions:[question(kind==="grammar"?"blank":"choice")],...(kind==="reading"?{passage_title:"",passage:"",vocabulary:""}:{})}};
}
