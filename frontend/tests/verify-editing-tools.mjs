import assert from "node:assert/strict";
import * as Y from "yjs";

export async function verifyEditingTools(teacher,learner){
  const editor=p=>p.getByRole("textbox",{name:"Shared lesson notes"});
  const board=p=>p.getByRole("region",{name:"Shared whiteboard"});
  const marker="Practice "+Date.now();
  // Start in a top-level paragraph, not a list item left by an earlier test.
  await editor(teacher).locator(":scope > p").first().click();
  await teacher.keyboard.press("Home");await teacher.keyboard.press("Enter");await teacher.keyboard.press("ArrowUp");
  await teacher.getByRole("button",{name:"Heading",exact:true}).click();
  await teacher.keyboard.insertText(marker);
  await learner.locator(".ProseMirror h2").filter({hasText:marker}).waitFor();
  await teacher.keyboard.press("Enter");
  await teacher.getByRole("button",{name:"Italic",exact:true}).click();
  await teacher.keyboard.insertText("Listening "+marker);
  await learner.locator(".ProseMirror em").filter({hasText:"Listening "+marker}).waitFor();
  await learner.locator(".ProseMirror em").filter({hasText:"Listening "+marker}).click();
  await learner.keyboard.press("End");await learner.keyboard.press("Enter");
  await learner.context().grantPermissions(["clipboard-read","clipboard-write","camera","microphone"],{origin:new URL(learner.url()).origin});
  const examples=["First "+marker,"Second "+marker];
  await learner.evaluate(lines=>navigator.clipboard.writeText(lines.join("\n")),examples);
  await learner.keyboard.press("Control+v");
  await teacher.locator(".ProseMirror p").filter({hasText:examples[0]}).waitFor();
  await teacher.locator(".ProseMirror p").filter({hasText:examples[1]}).waitFor();
  assert.equal(await teacher.locator(".ProseMirror li").filter({hasText:examples[1]}).count(),0);
  await learner.getByRole("button",{name:"Bullet list",exact:true}).click();
  await teacher.locator(".ProseMirror li").filter({hasText:examples[1]}).last().waitFor();
  console.log("Shared headings, italic, multiline clipboard paste and list verified");

  // Inspect only snapshots already delivered to this authorized participant by the sync service.
  await learner.evaluate(()=>window.__teachingSocket.addEventListener("message",event=>{
    const packet=JSON.parse(event.data);if(packet.snapshot)window.__qaSavedBoard=packet.snapshot;
  }));
  let last=null,values=[];
  async function until(check){
    const end=Date.now()+14000;
    do{
      const next=await learner.evaluate(()=>window.__qaSavedBoard);
      if(next&&next!==last){
        const doc=new Y.Doc();try{Y.applyUpdate(doc,Buffer.from(next,"base64"));values=[...doc.getMap("drawing").values()];}finally{doc.destroy();}
        last=next;
      }
      const result=check(values);if(result)return result;
      await new Promise(resolve=>setTimeout(resolve,120));
    }while(Date.now()<end);
    assert.fail("Expected drawing edit was not present in the recipient's saved board");
  }
  async function tool(page,name){await board(page).getByRole("group",{name:"Drawing tools"}).getByRole("button",{name,exact:true}).click();}
  const canvas=board(teacher).locator("canvas.interactive");
  await tool(teacher,"Draw");await canvas.scrollIntoViewIfNeeded();
  async function origin(){
    await canvas.scrollIntoViewIfNeeded();
    const b=await canvas.boundingBox();assert.ok(b);
    return [b.x+Math.min(b.width*0.55,270),b.y+Math.min(b.height*0.55,160)];
  }
  let [x,y]=await origin();
  const stamp=Date.now();
  await teacher.mouse.move(x,y);await teacher.mouse.down();await teacher.mouse.move(x+43,y+22,{steps:8});await teacher.mouse.up();
  const line=await until(els=>els.find(e=>e.type==="freedraw"&&e.strokeColor==="#204976"&&Math.abs(e.width-43)<3));
  await tool(teacher,"Select");
  [x,y]=await origin();
  await teacher.mouse.move(x+20,y+10);await teacher.mouse.down();await teacher.mouse.move(x+47,y+8,{steps:10});await teacher.mouse.up();
  await until(els=>els.find(e=>e.id===line.id&&e.x>line.x+15));
  await tool(teacher,"Erase");
  [x,y]=await origin();
  await teacher.mouse.move(x+43,y+10);await teacher.mouse.down();await teacher.mouse.move(x+58,y+14,{steps:6});await teacher.mouse.up();
  await until(els=>!els.some(e=>e.id===line.id));
  await tool(teacher,"Text");
  [x,y]=await origin();
  await teacher.mouse.click(x,y);await teacher.locator("textarea.excalidraw-wysiwyg").waitFor();
  await teacher.keyboard.insertText("Picture "+stamp);await teacher.keyboard.press("Escape");
  await until(els=>els.find(e=>e.type==="text"&&e.text==="Picture "+stamp));
  await teacher.keyboard.press("Control+z");
  await until(els=>!els.some(e=>e.type==="text"&&e.text==="Picture "+stamp));
  await teacher.keyboard.press("Control+Shift+z");
  await until(els=>els.find(e=>e.type==="text"&&e.text==="Picture "+stamp));
  await teacher.getByText("All changes saved.",{exact:true}).waitFor();
  console.log("Drawing, moving, erasing, board text, undo and redo verified in recipient snapshots");
}
