import { writeFile, mkdir } from 'node:fs/promises';
const logNo = process.argv[2] || '222248225314';
await mkdir('blogger-migration', {recursive:true});
const url = `https://m.blog.naver.com/PostView.naver?blogId=kknuhet&logNo=${logNo}&navType=by`;
const r = await fetch(url,{headers:{'User-Agent':'Mozilla/5.0','Referer':'https://m.blog.naver.com/kknuhet'}});
const html = await r.text();
await writeFile(`blogger-migration/naver-${logNo}.html`, html);
function decode(s){return (s||'').replace(/&#034;/g,'"').replace(/&quot;/g,'"').replace(/&#x3D;/g,'=').replace(/&amp;/g,'&').replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&#39;/g,"'");}
function strip(s){return decode(s.replace(/<br\s*\/?>/gi,'\n').replace(/<[^>]*>/g,'').replace(/<!--\s*-->\s*/g,''));}
const title = strip((html.match(/<div class="se-module se-module-text se-title-text">([\s\S]*?)<\/div>/)||[])[1] || (html.match(/property="og:title" content="([^"]+)/)||[])[1] || '');
const date = strip((html.match(/<p class="blog_date">([\s\S]*?)<\/p>/)||[])[1] || '');
const blocks=[];
const main=(html.match(/<div class="se-main-container">([\s\S]*?)<\/div>\s*<\/div>\s*<\/div>\s*<\/div>\s*<\/div>\s*<div class="post_footer/ )||[])[1] || html;
const compRe=/<div class="se-component ([^"]+)"[\s\S]*?(?=<div class="se-component |<\/div>\s*<\/div>\s*<\/div>\s*<\/div>\s*<div class="post_footer)/g;
let m;
while((m=compRe.exec(main))){
 const comp=m[0];
 if(m[1].includes('se-placesMap')){
   const data=decode((comp.match(/data-linkdata='([^']+)'/)||[])[1]||'');
   try{const j=JSON.parse(data); blocks.push({type:'map', name:j.name, address:j.address, lat:j.latitude, lng:j.longitude, tel:j.tel});}catch{}
 } else if(m[1].includes('se-image')){
   let src=decode((comp.match(/data-lazy-src="([^"]+)"/)||[])[1] || (comp.match(/"src"\s*:\s*"([^"]+)"/)||[])[1] || '');
   if(src){src=src.replace(/\?type=[^&]+/,''); blocks.push({type:'image', src});}
 } else if(m[1].includes('se-text') || m[1].includes('se-quotation')){
   const ps=[...comp.matchAll(/<p class="se-text-paragraph[^"]*"[\s\S]*?<\/p>/g)].map(x=>strip(x[0]).trim()).filter(Boolean);
   if(ps.length) blocks.push({type:'text', paragraphs:ps});
 }
}
console.log(JSON.stringify({logNo,title,date,blocks},null,2));
