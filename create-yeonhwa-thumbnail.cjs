const sharp = require('sharp');
const src = 'blog-assets/yeonhwa/01-representative.jpeg';
const out = 'blog-assets/yeonhwa/00-representative-text.jpeg';
const svg = `<svg width="1200" height="1200">
<defs><linearGradient id="shade" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity="0.75"/></linearGradient></defs>
<rect width="1200" height="1200" fill="url(#shade)"/>
<text x="600" y="965" text-anchor="middle" font-family="Arial, sans-serif" font-weight="700" font-size="72" fill="#fff" stroke="#000" stroke-width="8" paint-order="stroke">연화동갈비김치찜</text>
<text x="600" y="1060" text-anchor="middle" font-family="Arial, sans-serif" font-weight="700" font-size="60" fill="#fff" stroke="#000" stroke-width="7" paint-order="stroke">갈비김치찜 점심 후기</text>
</svg>`;
sharp(src).resize(1200, 1200, { fit: 'cover' }).composite([{ input: Buffer.from(svg) }]).jpeg({ quality: 92 }).toFile(out).then(info => console.log(JSON.stringify({ out, ...info }))).catch(err => { console.error(err); process.exit(1); });
