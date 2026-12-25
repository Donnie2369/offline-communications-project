// Calculator & Measuring page (2026-10-25): serve site/ on port 8767 (python3 -m http.server 8767), then node this file.
const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:390,height:900}});
const errs=[];p.on('pageerror',e=>errs.push(e.message));
await p.goto('http://127.0.0.1:8767/info/tools/');await p.waitForTimeout(500);
const cases=[['2+3×4',14],['(2+3)×4',20],['10÷4',2.5],['200×15%',30],['200+15%',230],['50−10%',45],['15%',0.15],['2^10',1024],['2^3^2',512],['-2^2',-4],
['2^-1',0.5],['5!',120],['0!',1],['sqrt(16)',4],['cbrt(-27)',-3],['root(81,4)',3],['sin(30)',0.5],['cos(90)',0],['tan(45)',1],['asin(1)',90],
['log(1000)',3],['ln(e)',1],['log2(8)',3],['exp(0)',1],['nCr(5,2)',10],['nPr(5,2)',20],['17 mod 5',2],['abs(-7)',7],['round(3.14159,2)',3.14],
['2π',2*Math.PI],['3(4+1)',15],['1.5E3',1500],['10^3',1000],['sinh(0)',0],['floor(2.7)+ceil(2.1)',5],['1/(4)',0.25]];
let bad=0;for(const [e,want] of cases){const got=await p.evaluate(e=>window.kjCalc(e,'deg'),e);if(Math.abs(got-want)>1e-9){bad++;console.log('FAIL',e,got,want);} }
console.log('calc cases:',cases.length,'bad:',bad);
console.log('rad sin(pi/2):',await p.evaluate(()=>window.kjCalc('sin(π/2)','rad')));
const conv=[['Length',1,5,0,0.3048],['Temperature',212,0,1,100],['Temperature',-40,1,0,-40],['Volume (liquid and dry)',1,3,0,3.785411784],['Weight / mass',1,5,0,0.45359237],['Fuel economy',30,0,1,7.84048610]];
for(const c of conv){const g=await p.evaluate(c=>window.kjConvert(c[0],c[1],c[2],c[3]),c);console.log(Math.abs(g-c[4])<1e-6?'ok  ':'FAIL',c[0],g);}
console.log('ohms 12V 2A:',await p.evaluate(()=>window.kjOhms('12','2','','')));
// clicking flow
for(const k of ['7','×','8','=']){ await p.click(`#mainKeys button[data-${k==='='?'act':'in'}="${k==='='?'eq':k}"]`);} 
console.log('screen 7×8 =',await p.textContent('#result'));
await p.click('#mainKeys button[data-act="clear"]');await p.click('#mainKeys button[data-act="sqrtNow"]');await p.click('#mainKeys button[data-in="9"]');await p.click('#mainKeys button[data-act="eq"]');
console.log('√9 =',await p.textContent('#result'));
await p.fill('#expr','2+(');await p.press('#expr','Enter');console.log('error text:',await p.textContent('#result'));
await p.click('#mSci');await p.fill('#expr','0.75');await p.click('[data-act="frac"]');console.log('0.75 as fraction:',await p.textContent('#result'));
await p.fill('#statIn','12, 15, 9, 22, 15');console.log('stats:',(await p.textContent('#statOut')).split('\n')[0]);

await p.click('[data-tab="convert"]');await p.fill('#freq','146.52');await p.waitForTimeout(100);console.log('antenna:',(await p.textContent('#antOut')).split('\n')[1]);

console.log('errors:',JSON.stringify(errs));await b.close();})();
