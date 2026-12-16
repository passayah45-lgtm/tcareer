// Generate a local, offline comparison from the synthetic-account screenshot manifests.
import {readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import {chromium} from "playwright";
const dir="D:/T-Career-Development/classroom-qa-temp/english-workspace-ui";
const read=async phase=>JSON.parse(await readFile(join(dir,phase,"index.json"),"utf8")).results;
const before=await read("before"),after=await read("after");
const valid=r=>/^(instructor|student|moderator)-[a-z-]+$/.test(r.name)&&/^[a-z0-9-]+\.jpg$/.test(r.image);
if(![...before,...after].every(valid))throw Error("Unexpected screenshot filename");
const names=[...new Set(after.map(r=>r.name))];
const image=(phase,r,label)=>r?'<figure><figcaption>'+label+'</figcaption><a href="'+phase+'/'+r.image+'"><img loading="lazy" alt="'+r.name+', '+label+'" src="'+phase+'/'+r.image+'"></a></figure>':'<p>No baseline captured at this width or in this appearance.</p>';
const sections=names.map(n=>{
 const views=after.filter(r=>r.name===n);
 const groups=views.map(r=>'<details'+(r.width===1280&&r.theme==="light"?' open':'')+'><summary>'+r.width+' px, '+r.theme+'</summary><div class="pair">'+image("before",before.find(b=>b.name===n&&b.width===r.width&&b.theme===r.theme),"Before")+image("after",r,"After")+'</div></details>').join("");
 const extra=n.endsWith("-dashboard")?'<p><a href="after/'+n+'-queue-1280-light.jpg">Desktop work queue</a> · <a href="after/'+n+'-queue-390-dark.jpg">Mobile work queue</a></p>':'';
 return '<section id="'+n+'"><h2>'+n.replaceAll("-"," ")+'</h2>'+extra+groups+'</section>';
}).join("");
const links=names.map(n=>'<a href="#'+n+'">'+n.replaceAll("-"," ")+'</a>').join(" ");
await writeFile(join(dir,"comparison.html"),'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>English workspace visual review</title><style>body{font:16px system-ui;margin:2rem;color:#182835}nav{display:flex;gap:.75rem;flex-wrap:wrap}summary{padding:.5rem;cursor:pointer}section{border-top:1px solid #cad2db;margin-top:2rem}.pair{display:grid;grid-template-columns:1fr 1fr;gap:1rem}figure{margin:0}img{max-width:100%;max-height:600px;border:1px solid #cad2db}figcaption{font-weight:600}@media(max-width:640px){.pair{grid-template-columns:1fr}}</style><h1>English workspace visual review</h1><p>Isolated local demo accounts. Select an image for full resolution.</p><nav>'+links+'</nav>'+sections+'</html>');
console.log(names.length,"role and page combinations indexed");
const browser=await chromium.launch({channel:"chrome"});
try{
 const p=await browser.newPage({viewport:{width:1440,height:860}});
 await p.goto(pathToFileURL(join(dir,"comparison.html")).href);
 for(const width of [1280,820,390])for(const theme of ["light","dark"]){
  const rows=after.filter(r=>r.width===width&&r.theme===theme);
  for(let i=0;i<rows.length;i+=12){
   await p.evaluate(async rows=>{
    document.body.innerHTML="";
    document.body.style.cssText="margin:8px;display:grid;grid-template-columns:repeat(4,1fr);gap:6px;background:#fff;color:#182835";
    for(const r of rows){const f=document.createElement("figure"),c=document.createElement("figcaption"),img=new Image();
     c.textContent=r.name+" "+r.width+" "+r.theme;img.src="./after/"+r.image;
     img.style.cssText="height:248px;width:100%;object-fit:contain;background:#e1e7eb";f.append(c,img);document.body.append(f);await img.decode()}
   },rows.slice(i,i+12));
   await p.screenshot({path:join(dir,"sheet-"+width+"-"+theme+"-"+i+".jpg"),type:"jpeg",quality:73});
  }
 }
}finally{await browser.close()}
