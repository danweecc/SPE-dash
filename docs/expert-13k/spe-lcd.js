// SPE 09_11_21_B_V3. Browser global SPELCD or CommonJS. No I/O.
(function(root) {
  'use strict';
  function bytes(s) {
    const h=s.replace(/\s+/g,'');
    if(!/^(?:[0-9a-f]{2})+$/i.test(h)) throw Error('Expected pairs of hex digits');
    return Uint8Array.from(h.match(/../g), x=>parseInt(x,16));
  }
  const font=new Uint8Array(256*8);
  font.set(bytes('00000000000000000808080808000800141414000000000014143e143e141400081e281c0a3c08003032040810260600182428102a241a0018081000000000000408101010080400100804040408100000082a1c2a0800000008083e0808000000000000180810000000003e00000000000000000018180000020408102000001c22262a32221c000818080808081c001c22020408103e003e04080402221c00040c14243e0404003e203c0202221c000c10203c22221c003e020408101010001c22221c22221c001c22221e0204180000181800181800000018180018081000040810201008040000003e003e00000010080402040810001c220204080008001c22021a2a2a1c001c2222223e2222003c22223c22223c001c22202020221c0038242222222438003e20203c20203e003e20203c202020001c22202e22221e002222223e222222001c08080808081c000e0404040424180022242830282422002020202020203e0022362a2a222222002222322a262222001c22222222221c003c22223c202020001c2222222a241a003c22223c282422001e20201c02023c003e080808080808002222222222221c0022222222221408002222222a2a2a1400222214081422220022222214080808003e02040810203e001c10101010101c0000201008040200001c04040404041c0008142200000000000000000000003e00100804000000000000001c021e221e0020202c3222223c0000001c2020221c0002021a2622221e0000001c223e201c000c12103810101000001e22221e021c0020202c32222222000800180808081c0004000c040424180020202428302824001808080808081c000000342a2a22220000002c322222220000001c2222221c0000003c223c20200000001a261e02020000002c322020200000001c201c023c001010381010120c000000222222261a000000222222140800000022222a2a14000000221408142200000022221e021c0000003e0408103e000408081008080400080808080808080010080804080810000000102a04000000')); // printable approximation of onboard ROM
  font.set(bytes('00121212121d10100808080f08080f000000083f00003f000808083f00003f0008080838080838000808080f0f0f0f000000083f38383f000000083f07073f000000083f3f3f3f000808083f38383f000808083f07073f000808083f3f3f3f000808083838383800000000003f000000000000003f0404040404040404040404000000003d050505050505050505050502020007040700001200003f003f000010100038083800001238282f282f28381207053d053d050702070505050505071038282828282838040c1425140c04000814223f000000000000003f110a0400080c0a290a0c0800040c1424140c0400080c0a090a0c08003f00000000000000000000000000003f01010101010101013f01010101010101010101010101013f20202020202020203f20202020202020202020202020203f00000708080807000000310a040a310000003c0202023c000c0c00000000000007040404340407001c04040405051d01080c0a393a3c3800000001121418100000000000000000003f202020202020203f000000000000003f000000010608103f0000003f0000003f0000003e0204043f000000070408083f0000003f0001013f000000272408083f000000300804043f000000000102043f0000001f20000020202020202020200000010102020407202000000000003f000000000000003f000000000000013f0808101021210202101020200000000000000000000000000202040409091212040408081010212108081010202000000404080810102020202020202020212100001f102020000000003f000000000000003c04080810100000010102020404242408081010202001010202040408080202040700001f100000003f00003f000101023e0000380822222424282f202000000000003f0000000001020c30000021210202040408080000000000000101090912122427000000000000033c0000101021210100000020200000003f000000000001063800001010200000000000202020202020203f1010203f0000003f0000003f0000003f0202043c0000003f0000040c04040e0000000c0204080e0000000e0204020e00000002060a0f020000000e080c020e0000000e080e0a0e00000000090d0b0909'),128*8); // exact CG-RAM upload
  const bars=["818282828283828282828382828282838282828284", "85888888888b888888888b888888888b888888888c", "81868686868986868686898686868689868686868c", "85878787878a878787878a878787878a8787878784"].map(bytes);
  function decode(input) {
    let b=typeof input==='string'?bytes(input):Uint8Array.from(input);
    if(b.length===367) b=Uint8Array.from([170,170,170,106,...b]);
    if(![371,376,378].includes(b.length) ||
       ![170,170,170,106,1,149,254,1].every((v,i)=>b[i]===v)) throw Error('Unexpected LCD frame');
    if((b.slice(7,369).reduce((x,y)=>x+y,0)&65535)!==(b[369]|b[370]<<8)) throw Error('LCD checksum mismatch');
    const cells=b.slice(9,329), attrs=b.slice(329,369), flags=b[8];
    const rows=Array.from({length:8},(_,r)=>Array.from(cells.slice(r*40,r*40+40),
      c=>c<95?String.fromCharCode(c+32):({170:'°',174:'✓',128:'µ'}[c]||' ')).join(''));
    const selected=[];
    for(let r=0;r<8;r++) for(let c=0;c<40;) {
      if(!(attrs[c]&(1<<r))){c++;continue;}
      const start=c;
      while(c<40 && (attrs[c]&(1<<r))) c++;
      selected.push({row:r,col:start,length:c-start,label:rows[r].slice(start,c).trim()});
    }
    const unit=rows[6].includes('TEMP') && cells[318]===0xaa && [0x23,0x26].includes(cells[319])
      ?String.fromCharCode(cells[319]+32):null;
    return {cells,attrs,flags,rows,selected,unit,suffix:b.slice(371)};
  }
  // Produce a row-major one-byte-per-pixel buffer. 1 = foreground.
  function pixels(screen, glyphs=font) {
    const out=new Uint8Array(240*64);
    for(let i=0;i<320;i++){
      const col=i%40,row=Math.floor(i/40),code=screen.cells[i];
      const invert=(screen.attrs[col]>>row)&1;
      const missing=(code>=95 && code<128)||code>230;
      for(let y=0;y<8;y++){
        const mask=missing && glyphs===font ? (y===0||y===6?62:y===7?0:34) : glyphs[8*code+y];
        for(let x=0;x<6;x++) out[(8*row+y)*240+col*6+x]=((mask>>(5-x))&1)^invert;
      }
    }
    return out;
  }
  function draw(canvas,screen,{scale=3,ink='#122d29',paper='#bfd69b',gap=0,glyphs=font}={}){
    if(!Number.isInteger(scale)||scale<1||scale>16||gap<0||gap>=scale) throw Error('Invalid pixel size');
    const bits=pixels(screen,glyphs);
    canvas.width=240*scale; canvas.height=64*scale;
    const ctx=canvas.getContext('2d');
    ctx.fillStyle=paper;ctx.fillRect(0,0,canvas.width,canvas.height);ctx.fillStyle=ink;
    for(let i=0;i<bits.length;i++) if(bits[i]) ctx.fillRect(i%240*scale,Math.floor(i/240)*scale,scale-gap,scale-gap);
  }
  // Firmware meter builder after integer quantization. Exact for 0..40.
  function meter(level,peak=level,over=false){
    if(![level,peak].every(n=>Number.isInteger(n)&&n>=0&&n<=40))throw Error('Expected integer steps 0..40');
    const out=bars[0].slice(), i=level>>1, j=peak>>1;
    out.set(bars[1].slice(0,i));out[i]=bars[level%2?1:2][i];
    if(peak>level && (!(peak%2)||peak>level+1)) out[j]=bars[peak%2?3:2][j];
    if(over)out[20]=0xad;
    return out;
  }
  function settings(s) {
    const r=s.rows, focus=s.selected.map(z=>z.label);
    if(r[0].includes('OTHER SETTINGS')&&r[2].includes('BNK A')&&r[3].includes('BNK B')){
      const a=s.cells[83]===174,b=s.cells[123]===174;
      return {page:'bank',focus,bank:a===b?null:a?'A':'B'};
    }
    if(r[0].includes('SETUP OPTIONS') && (r[2].includes('STORING DATA') || r[3].includes('STORING DATA')))return {page:'other',focus};
    if(r[0].includes('SETUP OPTIONS vs. INPUT') && r[2].includes('BEEP') && r[3].includes('START')){
      return {page:'setup',focus,beep:r[2].slice(23,26).trim(),startup:r[3].slice(23,27).trim()};
    }
    if(r[0].includes('TEMPERATURE AND FANS') && r[2].includes('TEMPERATURE SCALE') && r[3].includes('FAN MANAGEMENT')){
      return {page:'temperature',focus,temperature:r[2].slice(23,33).trim(),fan:r[3].slice(23,30).trim()};
    }
    return {page:'other',focus};
  }
  // Read-only suggestion for one step on an already-open settings page.
  // The caller must verify standby/RX, no pending keys, stable frame and intended input.
  function suggest(screen,field,target){
    const spec={
      bank:['bank','BNK',['A','B']],
      beep:['setup','BEEP',['Off','On']],startup:['setup','START',['Oprt','Stby']],
      temperature:['temperature','TEMPERATURE SCALE',['FAHRENHEIT','CELSIUS']],
      fan:['temperature','FAN MANAGEMENT',['CONTEST','NORMAL']]
    }[field];
    if(!Array.isArray(spec)||!spec[2].includes(target))throw Error('Unknown setting or value');
    const a=settings(screen);
    if(a.page!==spec[0]||!spec[2].includes(a[field])||(screen.flags&0xf8)!==0xd8) return {action:'stop'};
    if(a[field]===target)return {action:'matched',value:target};
    if(field==='bank'){
      const f=a.focus[0]||'';
      if(a.focus.length!==1||!/^\[[✓ ]\] BNK [AB]$/.test(f))return {action:'stop'};
      return f.endsWith(target)?{action:'select',key:0x11,from:a.bank,to:target}:
        {action:'move',key:target==='A'?0x0f:0x10};
    }
    const order=a.page==='setup'?['CONFIG','ANTENNA','CAT','MANUAL TUNE','DISPLAY','BEEP','START','TEMP/FANS','ALARMS LOG','TUN ANT','RX  ANT','EXIT']:['TEMPERATURE SCALE','FAN MANAGEMENT','SAVE'];
    const i=order.indexOf(a.focus[0]),j=order.indexOf(spec[1]);
    if(i<0||a.focus.length!==1)return {action:'stop'};
    return i===j?{action:'toggle',key:0x11,from:a[field],to:target}:{action:'move',key:i<j?0x10:0x0f};
  }
  const api={decode,draw,pixels,meter,settings,suggest,font:font.slice()};
  if(typeof module!=='undefined'&&module.exports)module.exports=api;
  else root.SPELCD=api;
})(globalThis);
