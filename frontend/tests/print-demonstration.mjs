import {chromium} from "playwright";
const chunks=[];
for await(const part of process.stdin) chunks.push(part);
const browser=await chromium.launch({channel:"chrome",chromiumSandbox:true});
try {
  const page=await browser.newPage({javaScriptEnabled:false,offline:true});
  await page.route("**/*",route=>route.abort());
  await page.setContent(Buffer.concat(chunks).toString("utf8"));
  if(!await page.evaluate(()=>getComputedStyle(document.querySelector("main")).display==="flex"
      && document.images.length===1 && document.images[0].naturalWidth>0))
    throw Error("Certificate styling or verification QR missing");
  if(await page.evaluate(()=>document.querySelector("main").scrollHeight>document.querySelector("main").clientHeight+1))
    throw Error("Certificate does not fit one page");
  process.stdout.write(await page.pdf({preferCSSPageSize:true,printBackground:true}));
}finally{await browser.close()}
