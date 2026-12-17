import {personalCareerPath} from "./catalogue-access";

export type DepartmentScope={
  key:string;department:string;name:string;title:string;pathway:string;
  mode:"executive"|"director"|"staff"|"author"|"review"|"publish";
};
export type Navigation = {
  departments?:DepartmentScope[];
  administration?:{verification:boolean;academic:boolean;health:boolean;highest:boolean};
  home:string;
  links:Record<string,string>;
  language_learner:boolean;
  personal:boolean;
  reviews:{offers:boolean;author:boolean;review:boolean;activate:boolean};
  manage_languages:boolean;
  certification?:boolean;
  certification_desk?:boolean;
  tenants:Record<"Organization"|"Recruiting"|"jobs"|"import",string[]|null>;
  languages:Record<string,{name:string;review:boolean}>;
};

export function tenantScope(path:string,nav?:Navigation){
  if(/^\/organization(\/|$)/.test(path))return path==="/organization/import"?nav?.tenants.import:nav?.tenants.Organization;
  if(/^\/recruiter\/jobs(\/|$)/.test(path))return nav?.tenants.jobs;
  return nav?.tenants.Recruiting;
}

const catalogue = "/language-learning/languages";
const academic = "Academic publishing";
const teacher = "Language teaching";

// Destinations come from the authenticated directory, never the browser's primary role.
// Public catalogues and individual lesson previews retain their own resource policies.
export function activeWorkspace(path:string, nav?:Navigation) {
  const space = (name:string, allowed=!!nav?.links[name], href=nav?.links[name]) =>
    ({name,allowed,href:allowed && href ? href : nav?.home});
  if (personalCareerPath(path)) return space("Personal career",!!nav?.personal,"/career-profile");
  if (/^\/settings\//.test(path)) return space("Account settings",true,"/settings/notifications");
  if (path==="/staff/invitations") return space("Staff invitations");
  if (path==="/departments") return space("Department workspace",!!nav?.departments?.length,"/departments");
  if (path==="/platform/staff") return space("Staff and access");
  if (path==="/platform/verification" || path==="/platform/academic-audit") {
    const ability=path.endsWith("verification")?"verification":"academic";
    return space("Platform administration",!!nav?.links["Platform administration"] && !!nav.administration?.[ability]);
  }
  if (path==="/platform/english-reviews") return space("Academic review");
  if (path==="/review/english-teacher-ratings") return space("Review moderation");
  if (path==="/language-learning/career-english/manage") return space("Professional categories");
  if (path==="/language-learning/academic") return space(academic);
  if (path==="/language-learning/academic/certification") return space(academic,!!nav?.certification_desk && !!nav.links[academic]);
  if (path===catalogue+"/manage") return space(academic,!!nav?.manage_languages);
  if (path.startsWith(catalogue+"/")) {
    const [code,task] = path.slice(catalogue.length+1).split("/");
    const grant = nav?.languages[code];
    if (task==="academic") return space(academic,!!grant);
    if (task==="review") return space(academic,!!grant?.review);
    if (task==="offer") return space(teacher);
    if (task==="practice") return space("Learning",!!nav?.language_learner);
    return null;
  }
  if (path===catalogue || /^\/language-learning\/(teachers|career-english)(\/|$)/.test(path)) return null;
  if (path.startsWith("/instructor/language-teaching")) return space(teacher);
  if (path.startsWith("/language-learning/messages") && !nav?.language_learner) return space(teacher);
  if (/^\/(language-learning|dashboard|onboarding)(\/|$)/.test(path)) return space("Learning",!!nav?.language_learner);
  if (path.startsWith("/instructor/")) return space("Course instructor");
  if (/^\/(platform|ai\/(admin|quality))(\/|$)/.test(path)) return space("Platform administration");
  if (path==="/ai/reviewer") return space("AI evaluation");
  if (path.startsWith("/reviewer/")) return space("LMS Review");
  if (/^\/(organization|recruiter|ai\/recruiter)(\/|$)/.test(path)) {
    const scope=tenantScope(path,nav);
    return space(path.startsWith("/organization")?"Organization":"Recruiting",scope===null||!!scope?.length);
  }
  if (/^\/(ai|certificates|subscribe|payment)(\/|$)/.test(path)) return space("Personal tools",!!nav?.personal);
  if (/^\/(quiz|learn)(\/|$)/.test(path)) return space("Course study",true,"/courses");
  return null;
}

// Only remember a workspace name. Its current URL and access always come from
// the latest directory, including when an appointment is withdrawn mid-session.
export function dashboardTarget(nav?:Navigation, workspace?:string) {
  if (!nav) return;
  if (workspace==="Department workspace" && nav.departments?.length) return "/departments";
  const href = workspace && nav.links[workspace];
  return href && href!=="/courses" ? href : nav.home;
}

export function siteLinks(path:string, nav?:Navigation, workspace?:string) {
  const target=dashboardTarget(nav,workspace);
  const language="/language-learning";
  const selected = path==="/" ? "/" :
    /^\/(courses|learn|quiz)(\/|$)/.test(path) ? "/courses" :
    /^\/tracks(\/|$)/.test(path) ? "/tracks" :
    /^\/(jobs|applications|saved-jobs)(\/|$)/.test(path) ? "/jobs" :
    /^\/language-learning(\/|$)/.test(path) && path!==target ? language :
    path===target || (activeWorkspace(path,nav)?.allowed && !path.startsWith("/settings/")) ? target : undefined;
  const links = [
    {href:"/",label:"Home"},
    ...(target && target!=="/courses" ? [{href:target,label:target==="/settings/notifications" ? "Account settings" : "Dashboard"}] : []),
    {href:"/courses",label:"Courses"},
    {href:nav?.language_learner ? language : catalogue,label:"Language Learning"},
    {href:"/tracks",label:"Tracks"},
    {href:"/jobs",label:"Jobs"},
  ];
  return links.map(link=>({...link,current:link.label==="Language Learning"?selected===language:link.href===selected}));
}
