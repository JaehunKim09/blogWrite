import { readFile } from 'node:fs/promises';

const BLOG_ID = '1998720908140516209';
const POST_ID = '2947597046406439748';
const BLOGGER_API = `https://www.googleapis.com/blogger/v3/blogs/${BLOG_ID}/posts`;
const GOOGLE_MAPS_URL = 'https://www.google.com/maps/search/?api=1&query=37.4183862%2C127.126449';
const MAP_CARD = `<div style="margin:16px 0;padding:16px;border:1px solid #ddd;border-radius:12px;background:#f8f9fa;"><p style="margin:0 0 8px 0;"><strong>Google Maps:</strong> Use the button below to open the exact pinned location.</p><p style="margin:0;"><a href="${GOOGLE_MAPS_URL}" target="_blank" rel="noopener" style="display:inline-block;padding:10px 14px;border-radius:8px;background:#1a73e8;color:#fff;text-decoration:none;font-weight:600;">Open Yeongatsu in Google Maps</a></p></div>`;

function parseEnv(text) {
  return Object.fromEntries(text.split(/\r?\n/)
    .map(line => line.match(/^\s*([^#=]+)=(.*)$/))
    .filter(Boolean)
    .map(match => [match[1].trim(), match[2].trim().replace(/^["']|["']$/g, '')]));
}

async function token() {
  const env = parseEnv(await readFile('.env', 'utf8'));
  if (env.BLOGGER_ACCESS_TOKEN) return env.BLOGGER_ACCESS_TOKEN;
  const body = new URLSearchParams({
    client_id: env.BLOGGER_CLIENT_ID || '',
    client_secret: env.BLOGGER_CLIENT_SECRET || '',
    refresh_token: env.BLOGGER_REFRESH_TOKEN || '',
    grant_type: 'refresh_token',
  });
  const response = await fetch('https://oauth2.googleapis.com/token', {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body,
  });
  if (!response.ok) throw new Error(`OAuth refresh failed: ${response.status}`);
  const json = await response.json();
  if (!json.access_token) throw new Error('OAuth refresh returned no access_token');
  return json.access_token;
}

function addMapCard(content) {
  if (content.includes('Open Yeongatsu in Google Maps')) return content;
  const locationList = /(<h2>Location<\/h2>\s*<ul>[\s\S]*?<\/ul>)/;
  if (!locationList.test(content)) throw new Error('Location section not found');
  return content.replace(locationList, `$1\n${MAP_CARD}`);
}

const accessToken = await token();
const getResponse = await fetch(`${BLOGGER_API}/${POST_ID}?fetchBody=true`, {
  headers: { Authorization: `Bearer ${accessToken}`, Accept: 'application/json' },
});
const postText = await getResponse.text();
if (!getResponse.ok) throw new Error(`Fetch post failed ${getResponse.status}: ${postText.slice(0, 200)}`);
const post = JSON.parse(postText);
const updatedContent = addMapCard(post.content || '');

const updateResponse = await fetch(`${BLOGGER_API}/${POST_ID}`, {
  method: 'PATCH',
  headers: {
    Authorization: `Bearer ${accessToken}`,
    Accept: 'application/json',
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({ content: updatedContent }),
});
const updateText = await updateResponse.text();
if (!updateResponse.ok) throw new Error(`Update failed ${updateResponse.status}: ${updateText.slice(0, 300)}`);
const updated = JSON.parse(updateText);

const publicResponse = await fetch(`${updated.url}?m=1`, { headers: { 'User-Agent': 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148' } });
const publicHtml = await publicResponse.text();
const result = {
  postId: updated.id,
  url: updated.url,
  mobileStatus: publicResponse.status,
  hasMapButton: publicHtml.includes('Open Yeongatsu in Google Maps'),
  hasGoogleMapsLink: publicHtml.includes('google.com/maps/search/?api=1'),
  hasImages: publicHtml.includes('mblogthumb-phinf.pstatic.net') || publicHtml.includes('blogger.googleusercontent.com'),
};
if (!result.hasMapButton || !result.hasGoogleMapsLink || !result.hasImages) {
  throw new Error(`Verification failed: ${JSON.stringify(result)}`);
}
console.log(JSON.stringify(result, null, 2));
