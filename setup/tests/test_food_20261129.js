// Food & water storage calculator (2026-11-29): serve site/ on port 8768 (python3 -m http.server 8768), then node this file.
const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:390,height:900}});
const errs=[];p.on('pageerror',e=>errs.push(e.message));let bad=0;
function ok(c,m){if(!c){bad++;console.log('FAIL',m);}else{console.log('ok  ',m);}}
await p.goto('http://127.0.0.1:8768/info/food/');await p.waitForTimeout(300);
// One adult, one year = the basic year supply.
let r=await p.evaluate(()=>window.kjFoodPlan({a11:1,days:365}));
const amt=n=>r.rows.find(x=>x.name===n).amount;
ok(Math.abs(amt('Grains')-400)<1e-9,'1 adult 1 year grains 400');
ok(Math.abs(amt('Dry beans and lentils')-60)<1e-9,'beans 60');
ok(Math.abs(amt('Powdered milk')-16)<1e-9,'milk 16');
ok(Math.abs(amt('Cooking oil')-10)<1e-9,'oil 10 qt');
ok(Math.abs(amt('Sugar or honey')-60)<1e-9,'sugar 60');
ok(Math.abs(amt('Salt (iodized)')-8)<1e-9,'salt 8');
ok(r.water===365,'water 1 gal a day');
ok(r.kcalPerAdultDay>=2000&&r.kcalPerAdultDay<=3200,'calories per adult a day '+r.kcalPerAdultDay);
// Children by age: 1-3 half, 4-6 0.7, 7-10 0.9.
r=await p.evaluate(()=>window.kjFoodPlan({a11:2,a7:1,a4:1,a1:1,days:365}));
ok(Math.abs(r.eaters-4.1)<1e-9,'2 adults + 7-10 + 4-6 + 1-3 = 4.1 portions');
ok(Math.abs(r.rows.find(x=>x.name==='Grains').amount-1640)<1e-6,'grains 1640');
// Water counts everyone, babies too, plus pets; heat doubles people's water.
r=await p.evaluate(()=>window.kjFoodPlan({a11:2,baby:1,pets:1,days:14}));
ok(r.water===(3+1)*14,'2 weeks, 3 people + pet = 56 gal');
r=await p.evaluate(()=>window.kjFoodPlan({a11:2,baby:1,pets:1,days:14,hot:true}));
ok(r.water===(6+1)*14,'hot: 98 gal');
ok(r.eaters===2,'baby not in food portions');
// Page: 4 people for 3 days, baby warning, Have column.
await p.fill('#a11','4');await p.selectOption('#dur','3');await p.waitForTimeout(100);
const sum=await p.textContent('#summary');ok(/4 people, 3 days/.test(sum)&&/12 gallons in all/.test(sum),'summary: '+sum);
ok(await p.isHidden('#babyWarn'),'no baby warning');
await p.fill('#baby','1');ok(await p.isVisible('#babyWarn'),'baby warning shows');
await p.fill('input[aria-label="Have: Drinking water"]','20');
const row=await p.textContent('#list tbody');ok(/done/.test(row),'water done when have >= need');
await p.fill('input[aria-label="Have: Grains"]','10');ok(/3\.2 lb/.test(await p.textContent('#need1')),'grains 13.2 - 10 = still need 3.2 lb');
ok((await p.inputValue('#baby'))==='1','baby box untouched');
await p.reload();await p.waitForTimeout(200);ok((await p.inputValue('#a11'))==='4','kept after reload');
console.log('errors:',JSON.stringify(errs));console.log(bad?'FAILED '+bad:'ALL OK');await b.close();process.exit(bad||errs.length?1:0);})();
