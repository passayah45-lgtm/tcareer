import {LanguageWorkspace} from "@/components/english/LanguageWorkspace";

export default async function Page({params}: {params: Promise<{path?: string[]}>}) {
  const {path = []} = await params;
  return <LanguageWorkspace key={path.join("/")} path={path}/>;
}
