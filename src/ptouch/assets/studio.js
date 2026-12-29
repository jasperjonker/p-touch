"use strict";
const $ = id => document.getElementById(id);
const post = (op, data={}) => window.webkit.messageHandlers.studio.postMessage(JSON.stringify({op,...data}));
const escapeHTML = s => String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const copy = obj => JSON.parse(JSON.stringify(obj));
const icons = {
 tag:'M3 4h10l8 8-9 9-9-9z M7 8h.2', text:'M4 7V4h16v3M12 4v16M8 20h8',
 barcode:'M3 5v14M6 5v14M8 5v14M12 5v14M16 5v14M18 5v14M21 5v14',
 qr:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h3v3h4v4M14 20h2M21 14h.1',
 image:'M3 4h18v16H3zM3 16l5-5 5 5 4-4 4 4M15 8h.1',
 line:'M4 20L20 4',box:'M3 5h18v14H3z',
 save:'M4 3h13l4 4v14H4zM8 3v6h8V3M8 21v-8h9v8',
 library:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 print:'M6 8V3h12v5M6 17H3V8h18v9h-3M6 14h12v7H6zM17 11h.2',
 undo:'M9 5L3 11l6 6M4 11h10q7 0 7 8',redo:'M15 5l6 6-6 6M20 11H10q-7 0-7 8',
 up:'M5 15l7-7 7 7',down:'M5 9l7 7 7-7',duplicate:'M8 8h13v13H8zM16 5V3H3v13h2',
 trash:'M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7M14 10v7',
 refresh:'M20 11a8 8 0 1 0-2 7M20 4v7h-7'
};
const icon = name => '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[name]+'"/></svg>';
const kinds={text:"Text",barcode:"Barcode",qr:"QR code",image:"Image",line:"Line",box:"Box"};
const widths=[4,6,9,12,18,24,36], D=360/25.4, rooms={4:48,6:64,9:106,12:150,18:234,24:320,36:454};
const mm = w => (w===4?3.5:w)+' mm';
let doc, chosen=0, device=null, busy=false, auto=true, width=9, result=null, zoom=1, seq=0, timer, saveTimer, toastTimer;
let saved=[], undo=[], redo=[], previousEdit='', lastTime=0, drag=null;
const active=()=>doc.items[chosen];
const room=()=> (rooms[width]-(doc?.border?14:0))/D;
const r2=n=>Math.round(n*100)/100;
function make(kind,value='BBX-1'){
 const base={kind,x:0,y:0,rotation:0,vertical:'center',value};
 const h=room();
 return Object.assign(base,{
   text:{font:'Sans',size:Math.max(3,Math.floor(h*2.55)),bold:true,italic:false,align:'center',spacing:.3},
   barcode:{format:'code128',module:3,caption:h>4,captionSize:6,height:Math.floor(h*9.5)/10},
   qr:{size:Math.floor(h*10)/10,ecc:'M'},image:{size:5,threshold:150},
   line:{size:14,height:2,stroke:.25},box:{size:18,height:Math.floor(h*9)/10,stroke:.25}
 }[kind]);
}
const blank=()=>({name:'',items:[],layout:'row',gap:1,align:'center',margin:1,length:0,border:false});
function message(s){
 clearTimeout(toastTimer); $('toast').textContent=s; $('toast').hidden=false;
 toastTimer=setTimeout(()=>$('toast').hidden=true,4300);
}
function snapshot(key=''){
 const now=Date.now();
 if(!key||key!==previousEdit||now-lastTime>750){
   undo.push([copy(doc),chosen]); if(undo.length>50) undo.shift();
 }
 previousEdit=key;lastTime=now;redo=[];
}
function historyStep(from,to){
 if(!from.length)return;
 to.push([copy(doc),chosen]);[doc,chosen]=from.pop();previousEdit='';refresh();
}
const libraryData=()=>({draft:doc,saved,quality:$('quality').checked});
function qualityStatus(){
 const enabled=$('quality').checked;
 const supported=device?.media==='Laminated'&&device.ink==='Black'&&device.power==='AC power'&&!device.error;
 $('qualityInfo').textContent=!enabled?'Standard · 360 dpi':supported?'360 × 720 dpi · slower':
   device?'Standard · requires AC and black laminated tape':'Check printer for 720 dpi';
}
function persist(notify=false){
 clearTimeout(saveTimer);post('store',{data:libraryData(),notify});
}
let page=0, editingRange=null, lastRange=null, pendingPlacement=null;
const numberedItem=()=>doc.items.find(i=>i.numbering);
const seriesCount=n=>Math.floor(Math.abs(n.end-Number(n.start))/n.step)+1;
function seriesValue(n,index){
 const direction=n.end>=Number(n.start)?1:-1;
 const value=Number(n.start)+index*direction*n.step;
 return n.before+String(value).padStart(n.start.startsWith('0')?n.start.length:1,'0')+n.after;
}
function updateSequence(){
 const n=numberedItem()?.numbering;
 if(n!==lastRange){lastRange=n;page=0;}
 $('sequence').hidden=!n;
 $('copiesTitle').textContent=n?'Copies each':'Copies';
 $('export').title=n?'Export the displayed label only':'Export monochrome PNG';
 const count=n?seriesCount(n):1;
 const total=count*Number($('copies').value);
 $('print').innerHTML=icon('print')+(n?'Print '+total:'Print');
 if(!n)return;
 $('editRange').textContent=n.start+' → '+(Number(n.start)+(count-1)*n.step*(n.end>=Number(n.start)?1:-1));
 $('pageNumber').textContent=(page+1)+' of '+count;
 $('firstPage').disabled=$('prevPage').disabled=page===0;
 $('lastPage').disabled=$('nextPage').disabled=page===count-1;
}
function showPage(next){
 page=Math.max(0,Math.min(next,seriesCount(numberedItem().numbering)-1));
 render();layers();inspector();
}
function openRange(item){
 if(!item)return;
 const old=item.numbering;
 const other=numberedItem();
 if(other&&other!==item){
   message('Edit or remove the existing numbering using the range above the label.');return;
 }
 let config=old;
 if(!config){
   const area=$('content'), value=item.value;
   let a=area.selectionStart,b=area.selectionEnd;
   let selected=value.slice(a,b);
   if(!/^\d+$/.test(selected)){
     const groups=Array.from(value.matchAll(/\d+/g));
     const group=groups.length===1?groups[0]:groups.find(m=>a>=m.index&&b<=m.index+m[0].length);
     if(!group&&groups.length){message('Select the digits you want to number first.');return;}
     if(group){a=group.index;b=a+group[0].length;}
     else {a=b=value.length;}
     selected=value.slice(a,b)||'1';
   }
   if(selected.length>12){message('Select up to 12 digits.');return;}
   config={before:value.slice(0,a),after:value.slice(b),start:selected,end:Math.min(999999999999,Number(selected)+9),step:1};
 }
 editingRange={item,config};
 $('startNumber').value=config.start;$('endNumber').value=config.end;$('stepNumber').value=config.step;
 $('clearRange').hidden=!old;
 rangeExample();$('numberDialog').showModal();$('endNumber').focus();$('endNumber').select();
}
function rangeExample(){
 const n={...editingRange.config,start:$('startNumber').value,end:+$('endNumber').value,step:+$('stepNumber').value};
 const valid=['startNumber','endNumber','stepNumber'].every(id=>/^\d{1,12}$/.test($(id).value))&&n.step>0;
 const count=valid?seriesCount(n):0, total=count*Number($('copies').value);
 $('seriesExample').textContent=valid?(count<=4?Array.from({length:count},(_,i)=>seriesValue(n,i)):
    [seriesValue(n,0),seriesValue(n,1),'…',seriesValue(n,count-1)]).join('   ·   '):'Enter whole numbers and a positive step.';
 $('seriesCount').textContent=total>500?'Choose up to 500 labels including copies.':
    total>0?total+' label'+(total===1?'':'s')+' in total, including copies.':'';
 $('applyRange').disabled=!valid||total>500||total<1;
 return n;
}
function setupSequence(){
 $('numberForm').oninput=rangeExample;
 $('numberForm').onsubmit=e=>{
   e.preventDefault();
   const n=rangeExample();if($('applyRange').disabled)return;
   snapshot();editingRange.item.numbering=n;editingRange.item.value=seriesValue(n,0);
   $('numberDialog').close();refresh();
 };
 $('cancelRange').onclick=()=>$('numberDialog').close();
 $('clearRange').onclick=()=>{
   snapshot();delete editingRange.item.numbering;$('numberDialog').close();refresh();
 };
 $('editRange').onclick=()=>openRange(numberedItem());
 $('firstPage').onclick=()=>showPage(0);$('prevPage').onclick=()=>showPage(page-1);
 $('nextPage').onclick=()=>showPage(page+1);$('lastPage').onclick=()=>showPage(Infinity);
}

function render(){
 updateSequence();
 const first=doc.items.find(item=>item.kind==='text');
 for(const item of doc.items){
   if(item.linked){
     if(first)item.value=first.value;
     else item.linked=false;
   }
 }
 const id=++seq;
 clearTimeout(timer);clearTimeout(saveTimer);
 $('undo').disabled=!undo.length;$('redo').disabled=!redo.length;
 $('print').disabled=$('export').disabled=true;
 timer=setTimeout(()=>post('render',{doc,width,page,device,quality:$('quality').checked,id}),18);
 saveTimer=setTimeout(()=>persist(),400);
}
function refresh(){
 $('name').value=doc.name;
 render();layers();inspector();settings();
}
function select(i){
 chosen=i;previousEdit='';layers();inspector();paintBoxes();
}
function layers(){
 $('count').textContent=doc.items.length;
 $('layers').innerHTML=doc.items.map((i,n)=>'<button class="'+(chosen===n?'active':'')+'" data-index="'+n+'">'+icon(i.kind)+'<span>'+escapeHTML(['image','box','line'].includes(i.kind)?kinds[i.kind]:displayedValue(i)||kinds[i.kind])+'</span></button>').join('');
 for(const b of $('layers').children)b.onclick=()=>select(+b.dataset.index);
 $('up').disabled=chosen<=0;$('down').disabled=chosen<0||chosen>=doc.items.length-1;
 $('duplicate').disabled=$('trash').disabled=!active();
}
function add(item){
 delete item.numbering;
 if(doc.items.length>=40)return message("Maximum 40 objects per design.");
 snapshot();
 if(doc.layout==='free'&&result?.boxes?.length){
   // Insert before centered/right-aligned artwork, leaving those anchors intact.
   const fixed=result.boxes.filter((b,n)=>!['center','end'].includes(doc.items[n].pinX));
   item.x=fixed.length?r2(Math.max(...fixed.map(b=>(b.x+b.w-result.left)/D))+doc.gap):0;
   item.y=0;delete item.pinX;item.pinY='center';
   pendingPlacement=item;
 }
 doc.items.push(item);chosen=doc.items.length-1;refresh();
 if($('content')){$('content').focus();$('content').select();}
}
function remove(){
 if(!active())return;
 snapshot();doc.items.splice(chosen,1);chosen=Math.min(chosen,doc.items.length-1);refresh();
}
function move(delta){
 if(!active()||!doc.items[chosen+delta])return;
 snapshot();const [item]=doc.items.splice(chosen,1);chosen+=delta;doc.items.splice(chosen,0,item);refresh();
}
function changeLayout(freeze=false){
 if(!result?.boxes||result.boxes.length!==doc.items.length)return;
 doc.items.forEach((i,n)=>{
   const b=result.boxes[n];i.x=r2((b.x-result.left)/D);i.y=r2((b.y-result.top)/D);
   i.pinY=i.vertical;
   if(doc.items.length===1)i.pinX=doc.align;
   else delete i.pinX;
 });
 if(!doc.length&&freeze) doc.length=r2(result.w/D);
 doc.layout='free';
}
function field(label,control){return '<label class="field"><span>'+label+'</span>'+control+'</label>';}
function num(obj,k,label,min,max,step=.1){
 return field(label,'<input type="number" data-key="'+k+'" min="'+min+'" max="'+max+'" step="'+step+'" value="'+obj[k]+'">');
}
function dropdown(obj,k,label,options){
 return field(label,'<select data-key="'+k+'">'+Object.entries(options).map(([key,v])=>'<option value="'+key+'" '+(String(obj[k])===key?'selected':'')+'>'+v+'</option>').join('')+'</select>');
}
function check(obj,k,label){
 return '<label class="check"><input type="checkbox" data-key="'+k+'" '+(obj[k]?'checked':'')+'>'+label+'</label>';
}
function group(obj,k,options){
 return '<div class="segments">'+Object.entries(options).map(([key,v])=>'<button data-key="'+k+'" data-choice="'+key+'" class="'+(obj[k]===key?'active':'')+'">'+v+'</button>').join('')+'</div>';
}
const grid=(...fields)=>'<div class="grid">'+fields.join('')+'</div>';
function bind(root,obj){
 for(const el of root.querySelectorAll('[data-key]')){
   const k=el.dataset.key;
   const button=el.tagName==='BUTTON',numeric=el.type==='number';
   const update=()=>{
     let val=button?el.dataset.choice:el.type==='checkbox'?el.checked:el.value;
     if(numeric){
       if(val===''||!Number.isFinite(+val)||+val<+el.min||+val>+el.max)return;
       val=+val;
       if(k==='module')val=Math.round(val);
     }
     if(k==='rotation')val=+val;
     if(obj[k]===val&&!(k==='x'&&obj.pinX)&&!(k==='y'&&obj.pinY))return;
     snapshot((numeric||el.id==='content')?chosen+k:'');
     if(k==='layout'&&val==='free')changeLayout();
     if(k==='x'||k==='y')manual(obj,k,val);
     else obj[k]=val;
     if(k==='fit'&&!val&&result?.boxes?.[chosen]?.size)obj.size=result.boxes[chosen].size;
     if(k==='size'&&obj.kind==='text'&&obj.fit){
       obj.fit=false;root.querySelector('[data-key="fit"]').checked=false;
     }
     if(button||el.type==='checkbox'||el.tagName==='SELECT')refresh();
     else {render();layers();}
   };
   el[button?'onclick':'oninput']=update;
   if(numeric)el.onchange=()=>{el.value=obj[k];};
 }
}
function settings(){
 const w=auto?'auto':String(width);
 const tape=field('Tape width','<select id="tape"><option value="auto" '+(auto?'selected':'')+'>'+(device?'Auto · '+mm(device.width):'Auto · offline')+'</option>'+widths.map(v=>'<option value="'+v+'" '+(w===String(v)?'selected':'')+'>'+mm(v)+'</option>').join('')+'</select>');
 $('settings').innerHTML='<div class="fields">'+tape+
 num(doc,'length','Length · mm (0 = auto)',0,500,1)+dropdown(doc,'layout','Layout',{row:'Auto row',free:'Free position'})+
 num(doc,'margin','Extra margins · mm',0,40,.5)+
 (doc.layout==='row'?num(doc,'gap','Gap · mm',0,50,.5)+dropdown(doc,'align','Row alignment',{start:'Left',center:'Center',end:'Right'}):'<div></div><div></div>')+
 '</div>'+check(doc,'border','Print a border');
 $('tape').onchange=e=>{auto=e.target.value==='auto';width=auto?(rooms[device?.width]?device.width:width):+e.target.value;refresh();};
 bind($('settings'),doc);
}
function displayedValue(item){
 const source=item.linked?doc.items.find(i=>i.kind==='text'):item;
 return source?.numbering?seriesValue(source.numbering,page):item.value;
}
function positionControls(item){
 const row=doc.layout==='row';
 const h=row?doc.align:item.pinX, v=row?item.vertical:item.pinY;
 const buttons=(axis,choice,labels)=>'<div class="segments">'+labels.map((label,n)=>{
   const value=['start','center','end'][n];
   return '<button data-axis="'+axis+'" data-position="'+value+'" aria-pressed="'+(value===choice)+'" class="'+(value===choice?'active':'')+'">'+label+'</button>';
 }).join('')+'</div>';
 return '<div class="position"><h3>'+(row&&doc.items.length>1?'Row position':'Position')+'</h3>'+
   buttons('x',h,['Left','Center','Right'])+buttons('y',v,['Top','Middle','Bottom'])+
   (row?'':grid(num(item,'x','X · mm',-500,500),num(item,'y','Y · mm',-200,200)))+'</div>';
}
function alignObject(axis,value){
 const item=active();
 snapshot();
 if(doc.layout==='row'){
   if(axis==='x')doc.align=value;
   else item.vertical=value;
 }else item[axis==='x'?'pinX':'pinY']=value;
 refresh();
}
function coordinates(axis){
 const b=result?.boxes?.[chosen];
 if(!b)return active()[axis];
 return r2((axis==='x'?b.x-result.left:b.y-result.top)/D);
}
function manual(item,axis,value){
 delete item[axis==='x'?'pinX':'pinY'];
 item[axis]=value;
 for(const button of $('right').querySelectorAll('[data-axis="'+axis+'"]')){
   button.classList.remove('active');button.setAttribute('aria-pressed','false');
 }
}

function inspector(){
 const i=active(), root=$('right');
 if(!i){root.innerHTML='<h2>Label</h2><p class="muted">Insert an object or select one on the label to edit its properties.</p>';return;}
 let view='<div class="row">'+icon(i.kind)+'<h2>'+kinds[i.kind]+'</h2></div>';
 if(['text','barcode','qr'].includes(i.kind))view+=field(i.kind==='text'?'Label text':'Encoded value','<textarea id="content" data-key="value" maxlength="600" spellcheck="false" '+(i.linked||i.numbering?'readonly':'')+'>'+escapeHTML(displayedValue(i))+'</textarea>');
 if(['text','barcode','qr'].includes(i.kind)&&!i.linked){
   view+='<button id="autoNumber">'+(i.numbering?'Edit auto numbering':'Auto numbering')+'</button>';
 }
 if(['barcode','qr'].includes(i.kind)&&!i.numbering&&doc.items.some(t=>t.kind==='text'))view+=check(i,'linked','Use first text object as data');
 view+=positionControls(i);
 if(i.kind==='text'){
   view+=grid(dropdown(i,'font','Typeface',{Sans:'Sans',Mono:'Mono',Serif:'Serif'}),num(i,'size','Size · pt',1,120,.5))+check(i,'fit','Fit text to tape')+
      grid(check(i,'bold','Bold'),check(i,'italic','Italic'),check(i,'underline','Underline'),check(i,'reverse','Reverse'))+
      '<div class="lineAlign"><span>Alignment within multiline text</span>'+group(i,'align',{left:'Left',center:'Center',right:'Right'})+'</div>'+
      num(i,'spacing','Line spacing · mm',0,12);
 }else if(i.kind==='barcode'){
   view+=dropdown(i,'format','Symbology',{code128:'Code 128',code39:'Code 39',ean13:'EAN-13',ean8:'EAN-8',upca:'UPC-A'})+
      grid(num(i,'module','Module · dots',2,12,1),num(i,'height','Height · mm',1,36))+
      check(i,'caption','Show readable text')+(i.caption?num(i,'captionSize','Caption · pt',2,24,.5):'')+
      '<p class="muted">Leave both ends clear for scanners.</p>';
 }else if(i.kind==='qr'){
   view+=num(i,'size','Maximum side · mm',1,36)+dropdown(i,'ecc','Error correction',{L:'Low',M:'Medium',Q:'Quartile',H:'High'})+
     '<p class="muted">Squares snap to whole printer dots. The quiet zone is included.</p>';
 }else if(i.kind==='image'){
   view+=num(i,'size','Width · mm',.1,200)+num(i,'threshold','Black threshold · 1–255',1,255,1);
 }else{
   view+=num(i,'size','Width · mm',.1,300)+(i.kind==='box'?num(i,'height','Height · mm',.1,36):'')+num(i,'stroke','Stroke · mm',.08,6,.05);
 }
 view+=dropdown(i,'rotation','Rotation',{0:'0°',90:'90°',180:'180°',270:'270°'})+'<p id="dimensions" class="muted"></p>';
 root.innerHTML=view;bind(root,i);
 if($('autoNumber')){
   $('autoNumber').onmousedown=e=>e.preventDefault();
   $('autoNumber').onclick=()=>openRange(i);
 }
 for(const button of root.querySelectorAll('[data-axis]')){
   button.onclick=()=>alignObject(button.dataset.axis,button.dataset.position);
 }
 dimensions();
}
function dimensions(){
 let b=result?.boxes?.[chosen];
 if(b&&doc.layout==='free'){
   for(const axis of ['x','y']){
     const input=$('right').querySelector('[data-key="'+axis+'"]');
     if(input&&input!==document.activeElement)input.value=coordinates(axis);
   }
 }
 const size=$('right').querySelector('[data-key="size"]');
 if(b?.size&&active()?.fit&&size&&document.activeElement!==size)size.value=b.size;
 if(b&&$('dimensions'))$('dimensions').textContent=(b.w/D).toFixed(1)+' × '+(b.h/D).toFixed(1)+' mm printed';
}
function paintBoxes(){
 const hits=$('hits');hits.replaceChildren();
 if(!result?.boxes)return;
 result.boxes.forEach((b,n)=>{
   const el=document.createElement('div');
   el.className='hit'+(chosen===n?' selected':'')+(b.outside?' bad':'');
   el.style.cssText='left:'+100*b.x/result.w+'%;top:'+100*b.y/result.h+'%;width:'+100*b.w/result.w+'%;height:'+100*b.h/result.h+'%';
   el.onpointerdown=e=>{
     if(e.button!==0)return;
     e.preventDefault();select(n);
     drag={x:e.clientX,y:e.clientY,baseX:b.x-result.left,baseY:b.y-result.top,scale:result.w/$('sheet').clientWidth,
           maxX:result.w-result.left*2-b.w,maxY:result.room-b.h,started:false};
   };
   hits.append(el);
 });
}
window.onpointermove=e=>{
 if(!drag)return;
 if(!e.buttons){drag=null;return;}
 const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
 if(!drag.started){
   if(Math.abs(dx)+Math.abs(dy)<3)return;
   snapshot();if(doc.layout==='row')changeLayout(true);drag.started=true;
 }
 const clamp=(v,m)=>Math.max(0,Math.min(m,v));
 if(Math.abs(dx)>=2||!active().pinX)manual(active(),'x',r2(clamp(drag.baseX+dx*drag.scale,drag.maxX)/D));
 if(Math.abs(dy)>=2||!active().pinY)manual(active(),'y',r2(clamp(drag.baseY+dy*drag.scale,drag.maxY)/D));
 if(!doc.length)doc.length=r2(result.w/D);
 if(!drag.frame)drag.frame=requestAnimationFrame(()=>{if(drag){drag.frame=0;directRender();}});
};
function directRender(){
 clearTimeout(timer);$('print').disabled=$('export').disabled=true;
 post('render',{doc,width,page,device,quality:$('quality').checked,id:++seq});
}
window.onpointerup=()=>{if(drag?.started)refresh();drag=null;};
function scale(){
 if(!result?.png)return;
 const view=$('viewport');
 const factor=Math.max(.01,Math.min((view.clientWidth-124)/result.w,(view.clientHeight-108)/result.h))*zoom;
 $('sheet').style.width=result.w*factor+'px';$('sheet').style.height=result.h*factor+'px';
 $('fit').textContent=zoom===1?'Fit':Math.round(zoom*100)+'%';
}
new ResizeObserver(scale).observe($('viewport'));
function canPrint(){
 const valid=result?.id===seq&&result?.png&&!result?.error;
 $('export').disabled=!valid;
 const n=numberedItem()?.numbering;
 const tooMany=n&&seriesCount(n)*Number($('copies').value)>500;
 $('print').disabled=!!(tooMany||busy||!valid||!device||device.error||device.width!==width||!$('copies').checkValidity()||!+$('copies').value);
 $('print').title=tooMany?'Limit of 500 labels including copies':device?.width!==width?'Match the loaded tape width to print':'Review and print';
}
function preview(data){
 if(data.id!==seq)return;
 if(pendingPlacement){
   const box=data.boxes?.[doc.items.indexOf(pendingPlacement)];
   pendingPlacement=null;
   if(box){
     const end=box.x+box.w-data.left;
     let needed=end;
     data.boxes.forEach((b,n)=>{
       const pin=doc.items[n].pinX;
       if(pin==='center'||pin==='end')needed=Math.max(needed,
         (end+Math.round(doc.gap*D))*(pin==='center'?2:1)+b.w);
     });
     if(needed>data.w-2*data.left){
       doc.length=r2((needed+2*data.left)/D);settings();render();return;
     }
   }
 }
 result=data;
 $('warning').hidden=!data.error;$('warning').textContent=data.error||'';
 $('sheet').style.visibility=data.png?'visible':'hidden';
 if(data.png){
   const live=device?.width===width;
   $('sheet').style.background=live?device.bg:'#fff';
   $('art').style.background=live?device.fg:'#111';
   $('art').style.maskImage='url("data:image/png;base64,'+data.png+'")';
   $('measure').textContent=(data.w/D).toFixed(1)+(numberedItem()?' mm each':' mm');$('heightLabel').textContent=mm(width);
   $('hint').textContent=device&&device.width!==width?'Loaded tape is '+mm(device.width)+'. Match the width to print.':
    doc.layout==='row'?'Drag an object to switch to free positioning.':'Drag to move  ·  Arrow keys to nudge  ·  Shift for 1 mm';
   scale();paintBoxes();dimensions();
 }
 canPrint();
}
function deviceInfo(data){
 device=data;qualityStatus();
 $('dot').className=data&&!data.error?'on':'';
 $('power').textContent=data?.power||'';
 $('cassette').replaceChildren();
 if(data){
   if(auto&&rooms[data.width])width=data.width;
   const swatch=document.createElement('span');swatch.id='swatch';swatch.style.background=data.bg;swatch.style.color=data.fg;
   swatch.textContent=data.ink+' on '+data.tape.toLowerCase();
   $('cassette').append(mm(data.width)+' · '+data.media,swatch, data.error||'');
 }else $('cassette').textContent='Offline · check USB';
 refresh();
}
function preset(key){
 snapshot();doc=blank();
 if(key!=='blank'){
   const title=make('text','BBX-1');
   if(key==='asset'){doc.items=[{...make('qr'),linked:true},title];doc.gap=1.5;}
   if(key==='code')doc.items=[make('barcode')];
   if(key==='plain')doc.items=[title];
   if(key==='double'){title.value='BBX-1\nBattery pack';title.fit=true;doc.items=[title];}
 }
 chosen=key==='asset'?1:doc.items.length?0:-1;zoom=1;refresh();
 if($('content')){$('content').focus();$('content').select();}
}
function library(){
 $('saved').replaceChildren();
 if(!saved.length)$('saved').textContent='Name your design and click Save to add it here.';
 saved.forEach((d,n)=>{
   const row=document.createElement('div');row.className='row';
   const open=document.createElement('button');open.textContent=d.name;open.className='open';
   open.onclick=()=>{snapshot();doc=copy(d);chosen=doc.items.length?0:-1;refresh();$('designs').close();};
   const del=document.createElement('button');del.innerHTML=icon('trash');del.title='Delete design';
   del.onclick=()=>{if(del.textContent!=='Delete?'){del.textContent='Delete?';return;}saved.splice(n,1);persist();library();};
   row.append(open,del);$('saved').append(row);
 });
 if(!$('designs').open)$('designs').showModal();
}
function save(){
 if(!doc.name.trim()){$('name').focus();message('Give the design a name first.');return;}
 doc.name=doc.name.trim();
 const existing=saved.findIndex(d=>d.name===doc.name);
 if(existing>=0)saved[existing]=copy(doc);else saved.unshift(copy(doc));
 persist(true);
}
function setup(){
 setupSequence();
 $('mark').innerHTML=icon('tag');
 for(const key of ['library','print','save','refresh','undo','redo'])$(key).insertAdjacentHTML('afterbegin',icon(key));
 for(const [kind,name] of Object.entries(kinds)){
   const b=document.createElement('button');b.innerHTML=icon(kind)+name;
   b.onclick=()=>kind==='image'?post('image'):add(make(kind));$('tools').append(b);
 }
 for(const [key,title] of Object.entries({up:'Move earlier',down:'Move later',duplicate:'Duplicate (Ctrl+D)',trash:'Delete'})){
   const b=document.createElement('button');b.id=key;b.title=title;b.innerHTML=icon(key);$('layerTools').append(b);
 }
 for(const [key,label] of Object.entries({plain:'Simple text',double:'Two lines',asset:'QR + asset ID',code:'Barcode + caption'})){
   const b=document.createElement('button');b.textContent=label;b.onclick=()=>preset(key);$('presets').append(b);
 }
 $('up').onclick=()=>move(-1);$('down').onclick=()=>move(1);
 $('duplicate').onclick=()=>{if(active())add(copy(active()));};$('trash').onclick=remove;
 $('undo').onclick=()=>historyStep(undo,redo);$('redo').onclick=()=>historyStep(redo,undo);
 $('name').oninput=e=>{snapshot('name');doc.name=e.target.value;render();};
 $('copies').oninput=()=>{updateSequence();canPrint();};
 $('library').onclick=library;$('save').onclick=save;$('close').onclick=()=>$('designs').close();
 $('new').onclick=()=>{preset('blank');$('designs').close();};
 $('export').onclick=()=>post('export',{doc,width,page});
 $('print').onclick=()=>post('print',{doc,width,device,quality:$('quality').checked,copies:+$('copies').value});
 $('quality').onchange=()=>{qualityStatus();render();};
 $('refresh').onclick=()=>post('refresh');
 $('fit').onclick=()=>{zoom=1;scale();};
 $('plus').onclick=()=>{zoom=Math.min(5,zoom*1.25);scale();};
 $('minus').onclick=()=>{zoom=Math.max(.35,zoom/1.25);scale();};
 document.addEventListener('keydown',e=>{
   if($('designs').open||$('numberDialog').open)return;
   const key=e.key.toLowerCase();
   if(e.ctrlKey&&['s','d','p','z','y'].includes(key)){
     if(key==='z'&&['INPUT','TEXTAREA'].includes(e.target.tagName))return;
     e.preventDefault();$(({s:'save',d:'duplicate',p:'print',z:e.shiftKey?'redo':'undo',y:'redo'})[key]).click();return;
   }
   if(['INPUT','TEXTAREA','SELECT'].includes(e.target.tagName)||!active())return;
   if(e.key==='Delete'||e.key==='Backspace'){e.preventDefault();remove();}
   if(key.startsWith('arrow')&&result?.boxes?.[chosen]){
     e.preventDefault();snapshot('nudge');if(doc.layout==='row')changeLayout(true);
     const k=['arrowup','arrowdown'].includes(key)?'y':'x';
     const pinned=k==='x'?active().pinX:active().pinY;
     const base=pinned?coordinates(k):active()[k];
     manual(active(),k,r2(base+(['arrowup','arrowleft'].includes(key)?-1:1)*(e.shiftKey?1:.1)));refresh();
   }
 });
}
function receive(event,data){
 switch(event){
 case 'init':{
   const o=data.options;
   $('quality').checked=data.library.quality??true;qualityStatus();
   saved=data.library.saved||[];width=o.width||9;auto=!o.width;$('copies').value=o.copies;
   doc=!o.text&&data.library.draft?data.library.draft:blank();
   if(o.text||!data.library.draft){
     doc.items=[make('text',o.text||'BBX-1')];doc.length=o.length||0;
   }
   chosen=doc.items.length?0:-1;
   refresh();break;
 }
 case 'busy':busy=data;$('refresh').disabled=busy;canPrint();break;
 case 'device':deviceInfo(data);break;
 case 'deviceError':deviceInfo(null);message(data);break;
 case 'preview':preview(data);break;
 case 'message':message(data);break;
 case 'image':add({...make('image'),data:data.data,size:Math.max(.1,Math.floor(Math.min(room()*.95*data.ratio,42)*10)/10)});break;
 }
}
setup();post('ready');
