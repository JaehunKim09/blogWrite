const url='https://hunystyload.blogspot.com/2026/06/yeongatsu-seongnam-city-hall-review.html';
const r=await fetch(url,{headers:{'User-Agent':'Mozilla/5.0'}});
const t=await r.text();
console.log('status',r.status,'len',t.length,'Yeongatsu',t.includes('Yeongatsu'),'mblog',t.includes('mblogthumb-phinf.pstatic.net'),'연가츠',t.includes('연가츠'));
console.log(t.match(/<title>[\s\S]*?<\/title>/)?.[0]);
console.log(t.slice(0,1000));
