import { writeFile } from 'node:fs/promises';
const url = 'https://m.blog.naver.com/PostList.naver?blogId=kknuhet&categoryNo=1&listStyle=post';
const r = await fetch(url, { headers: { 'User-Agent': 'Mozilla/5.0' } });
const t = await r.text();
await writeFile('blogger-migration/postlist.html', t);
const matches=[...t.matchAll(/(?:logNo|logno|postViewUrl|PostView\.naver|\/kknuhet\/)(?:[^0-9]{0,30})(\d{8,15})/g)].map(m=>m[1]);
console.log([...new Set(matches)].slice(0,50));
console.log('len', t.length);
