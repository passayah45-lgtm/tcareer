import {cp,mkdir} from "node:fs/promises";
const out=new URL("../public/classroom-assets/",import.meta.url);
await mkdir(out,{recursive:true});
await cp(new URL("../node_modules/@excalidraw/excalidraw/dist/prod/fonts/",import.meta.url),new URL("fonts/",out),{recursive:true});
