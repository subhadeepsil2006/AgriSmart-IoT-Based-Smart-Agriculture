const fs = require('fs');
const files = fs.readdirSync('android/app/src/main/assets/public/assets');
const indexFile = files.find(f => f.startsWith('index-'));
const code = fs.readFileSync('android/app/src/main/assets/public/assets/' + indexFile, 'utf8');
console.log('Contains Render URL:', !!code.match(/smartagri-o2gw\.onrender\.com/));
console.log('Contains Local IP 103:', !!code.match(/192\.168\.1\.103/));
console.log('Contains Local IP 200:', !!code.match(/10\.169\.60\.200/));
console.log('Contains /api:', !!code.match(/\/api/));
