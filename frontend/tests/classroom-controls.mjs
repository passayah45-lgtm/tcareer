export async function secondaryControl(page,name){
  const more=page.getByRole("button",{name:"More options",exact:true});
  if(await more.isVisible()&&await more.getAttribute("aria-expanded")==="false")await more.click();
  return page.getByRole("button",{name,exact:true});
}
