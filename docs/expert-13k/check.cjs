const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const lcd=require('./spe-lcd.js');
const html=fs.readFileSync(path.join(__dirname,'LCD-workbench.html'),'utf8');
const examples=JSON.parse(/const samples=(\{.*\});/.exec(html)[1]);
// Make sure the offline demo embeds exactly the committed capture bytes.
for (const [name, hex] of Object.entries(examples)) {
  const file = path.join(__dirname, 'examples', 'lcd-' + name.toLowerCase() + '.bin');
  assert.equal(fs.readFileSync(file).toString('hex'), hex, name);
}
assert.deepEqual(Buffer.from(lcd.font), fs.readFileSync(path.join(__dirname, 'spe-font.bin')));
const screens=Object.fromEntries(Object.entries(examples).map(([k,h])=>[k,lcd.decode(h)]));
assert.equal(screens.STANDBY.unit,'C');
assert.equal(lcd.settings(screens.MENU).bank,'A');
assert.equal(lcd.suggest(screens.MENU,'bank','B').key,16);
assert.equal(lcd.suggest(screens.Setup,'beep','On').key,16);
assert.equal(lcd.suggest(screens.Temperature,'temperature','CELSIUS').key,17);
assert.equal(lcd.suggest(screens.Fan,'fan','NORMAL').action,'matched');
assert.equal(lcd.suggest(screens.STANDBY,'startup','Stby').action,'stop');
assert.equal(lcd.settings(screens.Save).focus[0],'SAVE');
assert.deepEqual(lcd.decode(examples.MENU.slice(8)),screens.MENU);
assert.throws(()=>lcd.decode(examples.MENU.slice(0,-2)+'00'),/checksum/);
assert.equal(lcd.pixels(screens.STANDBY).length,15360);
const hash=crypto.createHash('sha256');
for(let level=0;level<=40;level++)for(let peak=level;peak<=40;peak++)hash.update(lcd.meter(level,peak));
assert.equal(hash.digest('hex'),'7371839c2b4692c19fba62a1989f37fa10211ce3376b49afd30b84d31ff38f43');
assert.deepEqual(lcd.meter(40,40,true),screens.Meters.cells.slice(280,301));
console.log('Passed LCD, menu, checksum, 861 meter combinations and overrange checks.');
