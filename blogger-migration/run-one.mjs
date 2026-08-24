import { mkdir, readFile, writeFile, stat } from 'node:fs/promises';
import { createWriteStream } from 'node:fs';
import path from 'node:path';

const BLOG_ID = '1998720908140516209';
const BLOG_URL = 'https://hunystyload.blogspot.com/';
const WORK = 'blogger-migration';
const STATE = 'blogger-migration-state.json';
const PHOTO_ROOT = 'C:/Users/kknuh/OneDrive/Desktop/블로그사진';
const BLOGGER_API = `https://www.googleapis.com/blogger/v3/blogs/${BLOG_ID}/posts/`;

const htmlEsc = (s='') => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const decode = (s='') => s.replace(/&#034;/g,'"').replace(/&quot;/g,'"').replace(/&#x3D;/g,'=').replace(/&amp;/g,'&').replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&#39;/g,"'").replace(/&nbsp;/g,' ');
const strip = (s='') => decode(s.replace(/<br\s*\/?>/gi,'\n').replace(/<[^>]*>/g,'').replace(/<!--\s*-->\s*/g,'')).replace(/[\u200b\u00a0]/g,' ').trim();
const sanitize = (s='') => s.replace(/[\\/:*?"<>|]/g,'').replace(/\s+/g,'').slice(0,30) || '네이버맛집';

async function readState(){
  try { return JSON.parse(await readFile(STATE,'utf8')); } catch { return { migrated: [] }; }
}
async function discover(){
  const all=[];
  for(let page=1; page<=20; page++){
    const url=`https://m.blog.naver.com/api/blogs/kknuhet/post-list?categoryNo=1&page=${page}&itemCount=30`;
    const r=await fetch(url,{headers:{'User-Agent':'Mozilla/5.0','Referer':'https://m.blog.naver.com/kknuhet'}});
    if(!r.ok) throw new Error(`Naver list fetch failed ${r.status}`);
    const j=await r.json();
    const items=j?.result?.items||[];
    if(!items.length) break;
    for(const it of items){ all.push({logNo:String(it.logNo), title:it.titleWithInspectMessage, addDate:Number(it.addDate||0)}); }
  }
  return all.sort((a,b)=>a.addDate-b.addDate);
}
async function extract(logNo){
  await mkdir(WORK,{recursive:true});
  const url=`https://m.blog.naver.com/PostView.naver?blogId=kknuhet&logNo=${logNo}&navType=by`;
  const r=await fetch(url,{headers:{'User-Agent':'Mozilla/5.0','Referer':'https://m.blog.naver.com/kknuhet'}});
  if(!r.ok) throw new Error(`Naver post fetch failed ${r.status}`);
  const html=await r.text();
  await writeFile(`${WORK}/naver-${logNo}.html`, html);
  const title=strip((html.match(/<div class="se-module se-module-text se-title-text">([\s\S]*?)<\/div>/)||[])[1] || (html.match(/property="og:title" content="([^"]+)/)||[])[1] || '');
  const date=strip((html.match(/<p class="blog_date">([\s\S]*?)<\/p>/)||[])[1] || '');
  const blocks=[];
  const compRe=/<div class="se-component ([^"]+)"[\s\S]*?(?=<div class="se-component |<div class="post_footer|<div class="postbtn_like_wrap)/g;
  let m;
  while((m=compRe.exec(html))){
    const comp=m[0];
    if(m[1].includes('se-placesMap')){
      const data=decode((comp.match(/data-linkdata='([^']+)'/)||[])[1]||'');
      try{const j=JSON.parse(data); if(j.name||j.address) blocks.push({type:'map', name:j.name, address:j.address, lat:j.latitude, lng:j.longitude, tel:j.tel});}catch{}
    } else if(m[1].includes('se-image')){
      let src=decode((comp.match(/data-lazy-src="([^"]+)"/)||[])[1] || (comp.match(/"src"\s*:\s*"([^"]+)"/)||[])[1] || '');
      if(src && src.includes('mblogthumb')){ src=src.replace(/\?type=[^&]+/,''); if(!blocks.some(b=>b.type==='image'&&b.src===src)) blocks.push({type:'image', src}); }
    } else if(m[1].includes('se-text') || m[1].includes('se-quotation')){
      const ps=[...comp.matchAll(/<p class="se-text-paragraph[^"]*"[\s\S]*?<\/p>/g)].map(x=>strip(x[0])).filter(x=>x && x !== '​');
      if(ps.length) blocks.push({type:'text', paragraphs:ps});
    }
  }
  const images=blocks.filter(b=>b.type==='image');
  const maps=blocks.filter(b=>b.type==='map');
  if(!title || images.length===0) throw new Error(`Extraction incomplete: title=${!!title}, images=${images.length}`);
  const extracted={logNo,title,date,sourceUrl:url,blocks,images,maps};
  await writeFile(`${WORK}/extracted-${logNo}.json`, JSON.stringify(extracted,null,2));
  return extracted;
}
function yymmdd(date){
  const m=String(date).match(/(20\d{2})\.\s*(\d{1,2})\.\s*(\d{1,2})/);
  if(!m){ const d=new Date(); return String(d.getFullYear()).slice(2)+String(d.getMonth()+1).padStart(2,'0')+String(d.getDate()).padStart(2,'0'); }
  return m[1].slice(2)+m[2].padStart(2,'0')+m[3].padStart(2,'0');
}
async function downloadImages(extracted, storeName){
  const folder=path.join(PHOTO_ROOT, `${yymmdd(extracted.date)}${sanitize(storeName)}`);
  await mkdir(folder,{recursive:true});
  let i=0;
  for(const img of extracted.images){
    i++;
    const u=new URL(img.src); u.searchParams.set('type','w800');
    const orig=decodeURIComponent(path.basename(u.pathname)).replace(/[^A-Za-z0-9가-힣._-]/g,'_') || `image${i}.jpg`;
    const file=path.join(folder, `${String(i).padStart(2,'0')}_${orig}`);
    const r=await fetch(u,{headers:{'User-Agent':'Mozilla/5.0','Referer':extracted.sourceUrl}});
    if(!r.ok) throw new Error(`Image download failed ${r.status}: ${img.src}`);
    const buf=Buffer.from(await r.arrayBuffer());
    if(buf.length < 1000) throw new Error(`Image too small (${buf.length} bytes): ${img.src}`);
    await writeFile(file, buf);
    img.localPath = file.replaceAll('\\','/');
    img.filename = path.basename(file);
    img.bytes = buf.length;
    img.bloggerSrc = u.toString();
  }
  return folder.replaceAll('\\','/');
}
async function token(){
  const env=Object.fromEntries((await readFile('.env','utf8')).split(/\r?\n/).map(l=>l.match(/^\s*([^#=]+)=(.*)$/)).filter(Boolean).map(m=>[m[1].trim(), m[2].trim().replace(/^['"]|['"]$/g,'')]));
  if(env.BLOGGER_ACCESS_TOKEN) return env.BLOGGER_ACCESS_TOKEN;
  const body=new URLSearchParams({client_id:env.BLOGGER_CLIENT_ID||'',client_secret:env.BLOGGER_CLIENT_SECRET||'',refresh_token:env.BLOGGER_REFRESH_TOKEN||'',grant_type:'refresh_token'});
  const r=await fetch('https://oauth2.googleapis.com/token',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body});
  if(!r.ok) throw new Error(`OAuth refresh failed ${r.status}`);
  const j=await r.json();
  if(!j.access_token) throw new Error('OAuth refresh returned no access_token');
  return j.access_token;
}
async function recentLinks(accessToken){
  const r=await fetch(`${BLOGGER_API}?fetchBodies=false&maxResults=20`,{headers:{Authorization:`Bearer ${accessToken}`,Accept:'application/json'}});
  if(!r.ok) return [];
  const j=await r.json();
  return (j.items||[]).filter(p=>p.url&&p.title).slice(0,5).map(p=>({title:p.title,url:p.url}));
}
function compose(extracted, links){
  const map=extracted.maps[0]||{};
  const title='Yeongatsu Seongnam City Hall Review: Japanese Tonkatsu, Cheese Cutlet and Udon';
  const store='Yeongatsu (연가츠)';
  const address=map.address ? `${map.address}` : 'Address was not confirmed in the source post.';
  const gmap=map.lat&&map.lng ? `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${map.lat},${map.lng}`)}` : '';
  const mapCard = gmap ? `<div style="margin:16px 0;padding:16px;border:1px solid #ddd;border-radius:12px;background:#f8f9fa;"><p style="margin:0 0 8px 0;"><strong>Google Maps:</strong> Use the button below to open the exact pinned location.</p><p style="margin:0;"><a href="${gmap}" target="_blank" rel="noopener" style="display:inline-block;padding:10px 14px;border-radius:8px;background:#1a73e8;color:#fff;text-decoration:none;font-weight:600;">Open Yeongatsu in Google Maps</a></p></div>` : '';
  const related = links.length ? `<p>For more Korea restaurant ideas, you may also like ${links.slice(0,2).map(l=>`<a href="${htmlEsc(l.url)}">${htmlEsc(l.title)}</a>`).join(' and ')}.</p>` : '';
  const figs=extracted.images.map((img,idx)=>`<figure><img src="${htmlEsc(img.bloggerSrc)}" alt="${idx===0?'Exterior or entrance photo from Yeongatsu near Seongnam City Hall':idx===1?'Menu board at Yeongatsu Seongnam':idx<=4?'Cheese tonkatsu and small yubu udon ordered at Yeongatsu':'Yeongatsu tonkatsu, udon, and table details'}" loading="lazy"><figcaption>${idx+1}. ${idx===0?'Yeongatsu near Seongnam City Hall.':idx===1?'The menu shared in the original visit.':idx<=4?'Cheese cutlet and small yubu udon from the visit.':'A detail from the Yeongatsu meal.'}</figcaption></figure>`).join('\n');
  const labels=['Seongnam Restaurants','Tonkatsu','Korean Restaurant Review','Japanese Food Korea','Udon','Yeongatsu'];
  const content=`<p><strong>${store}</strong> is a small Japanese-style tonkatsu restaurant near Seongnam City Hall (성남시청). This review is based on a February 2021 revisit, when the order was cheese cutlet and a small yubu udon after a very satisfying first visit for loin tonkatsu.</p>
<h2>Location</h2>
<ul><li><strong>Restaurant:</strong> ${store}</li><li><strong>Address from the Naver post:</strong> ${htmlEsc(address)}</li>${map.tel?`<li><strong>Phone from the Naver map:</strong> ${htmlEsc(map.tel)}</li>`:''}${gmap?`<li><strong>Map:</strong> <a href="${gmap}" target="_blank" rel="noopener">Open this location in Google Maps</a></li>`:''}<li><strong>Nearest subway station:</strong> not confirmed from the source post.</li></ul>
${mapCard}
<h2>What We Ordered</h2>
<p>The original post says the first visit was for loin tonkatsu and yubu udon with a small cutlet. On this revisit, the order changed to <strong>cheese cutlet</strong> and <strong>small yubu udon</strong>.</p>
<p>The reviewer’s personal rule was simple: try the basic menu on the first visit. Since the loin cutlet had already made a strong impression, the second visit was the right time to try another menu item.</p>
${figs}
<h2>Cheese Tonkatsu Review</h2>
<p>The cheese cutlet was described as tasty, with a good amount of cheese and a crisp Japanese-style fry. The frying oil did not taste heavy or stale, and the coating was crisp without scraping the roof of the mouth.</p>
<p>One memorable detail was the salt. Instead of only using tonkatsu sauce or wasabi, Yeongatsu served the cutlet with Andes salt, and the source review strongly praised that combination.</p>
<h2>Yubu Udon Review</h2>
<p>The reviewer personally was not a big udon fan, but the companion liked udon. Their verdict was positive: a balanced soy-sauce flavor, bonito aroma, a rich broth, and pleasantly springy noodles.</p>
<h2>Final Thoughts</h2>
<p>The source review calls Yeongatsu a genuinely good restaurant and says the basic loin cutlet was personally even better than the cheese cutlet. If you are looking for tonkatsu near Seongnam City Hall, this is a useful place to keep on your list.</p>
${related}
<p><em>Source: migrated and rewritten from the author’s Naver Blog post, preserving the original visit details and photos.</em></p>`;
  return {title, content, labels, store};
}
async function publish(accessToken, post){
  const r=await fetch(`${BLOGGER_API}?isDraft=false`,{method:'POST',headers:{Authorization:`Bearer ${accessToken}`,Accept:'application/json','Content-Type':'application/json'},body:JSON.stringify({kind:'blogger#post',blog:{id:BLOG_ID},title:post.title,content:post.content,labels:post.labels})});
  const text=await r.text();
  if(!r.ok) throw new Error(`Blogger publish failed ${r.status}: ${text.slice(0,300)}`);
  return JSON.parse(text);
}
async function verify(url, phrase, expectMap=false){
  const r=await fetch(`${url}?m=1`,{headers:{'User-Agent':'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148'}});
  const t=await r.text();
  const hasImages=/mblogthumb-phinf\.pstatic\.net|blogger\.googleusercontent\.com/.test(t);
  const hasMapLink=t.includes('google.com/maps/search/?api=1');
  return {status:r.status, ok:r.status===200 && t.includes(phrase) && hasImages && (!expectMap || hasMapLink), hasImages, hasMapLink};
}

const state=await readState();
const migrated=new Set((state.migrated||[]).map(x=>String(x.naverLogNo||x.logNo)));
const posts=await discover();
const candidate=posts.find(p=>!migrated.has(p.logNo));
if(!candidate){ console.log(JSON.stringify({silent:true})); process.exit(0); }
const extracted=await extract(candidate.logNo);
const accessToken=await token();
const links=await recentLinks(accessToken);
const draft=compose(extracted, links);
const photoFolder=await downloadImages(extracted, draft.store.replace(/ \(.+\)/,''));
await writeFile(`${WORK}/body-${extracted.logNo}.html`, draft.content);
await writeFile(`${WORK}/extracted-${extracted.logNo}.json`, JSON.stringify(extracted,null,2));
const pub=await publish(accessToken, draft);
const v=await verify(pub.url, 'Yeongatsu', extracted.maps.length > 0);
if(!v.ok) throw new Error(`Verification failed: status=${v.status}, url=${pub.url}`);
const record={naverLogNo:extracted.logNo, naverTitle:extracted.title, naverDate:extracted.date, bloggerTitle:draft.title, bloggerUrl:pub.url, bloggerPostId:pub.id, photoFolder, imageCount:extracted.images.length, migratedAt:new Date().toISOString(), verified:v};
state.migrated = [...(state.migrated||[]), record];
await writeFile(STATE, JSON.stringify(state,null,2));
console.log(JSON.stringify(record,null,2));
