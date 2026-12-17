/* SPDX-License-Identifier: GPL-3.0-only */
'use strict';
const $ = id => document.getElementById(id);
const names = {scan:'发现设备',bind:'绑定确认',unbind:'解除绑定',pause:'暂停中继数据',resume:'恢复中继数据',pulse:'上行脉冲回读'};
let state = {}, slot = 'S01', ticket = '', busy = false, generation = 0, samples = [];
let lastFrame = 0, feedback = '', apiOK = false;
Object.assign(names,{video_on:'图传开启',video_off:'图传关闭',telemetry_on:'遥测开启',telemetry_off:'遥测关闭'});
function text(id, value) { $(id).textContent = value; }
function chart() {
  const canvas = $('trace'), width = Math.max(120,canvas.clientWidth);
  canvas.width = width; canvas.height = 62;
  const ctx = canvas.getContext('2d');
  ctx.strokeStyle='#d7e6f5';
  for(const y of [5,30,58]) { ctx.beginPath(); ctx.moveTo(0,y); ctx.lineTo(width,y); ctx.stroke(); }
  if (!samples.length) return;
  ctx.strokeStyle='#1666d4'; ctx.lineWidth=2; ctx.beginPath();
  samples.forEach((q,i) => { const x=4+i*(width-8)/39, y=58-q*.53;
    if(i) ctx.lineTo(x,y); else ctx.moveTo(x,y); });
  ctx.stroke();
}
function render() {
  const nodes = state.nodes || {}, radio = nodes[slot];
  const active = state.selected === slot, paused = state.paused;
  const sample = apiOK && active && !paused && state.sample?.slot === slot ? state.sample : null;
  const f=state.forwarding||{}, jpg=sample?.jpeg;
  document.body.dataset.flow=sample&&(jpg||f.telemetry)?'on':'off';
  for(const k of ['video','telemetry']){
    const b=$(k), on=active&&!!f[k];
    b.disabled=busy||!apiOK||!active||paused;
    b.setAttribute('aria-checked',String(on));
    text(k,(k==='video'?'图传':'遥测')+' · '+(on?(paused?'暂停':'开启'):'关闭'));
  }
  text('crc',jpg?'CRC32 '+sample.crc:'CRC32 —');
  text('counters',active?'遥测 '+f.telemetry_count+' 组 · 跳过 '+f.skipped+' 帧 · 拒收 '+f.rejected:'等待绑定');
  $('usbPanel').hidden=state.usb==null;
  $('usbRows').replaceChildren(...['GM','S01','S02','S03'].map(key=>{
    const cell=document.createElement('div'), val=document.createElement('b');
    cell.textContent=key;
    val.textContent=state.usb?.[key]?.dbm!=null?state.usb[key].dbm+' dBm':'—';
    cell.append(val);return cell;
  }));
  text('slot',slot); text('count',Object.keys(nodes).length+' 个端点');
  text('ground',apiOK ? '服务在线' : '等待本机服务');
  text('relay',!apiOK ? 'UNKNOWN' : paused ? '数据已暂停' : state.relay_pid ? '进程 '+state.relay_pid : '等待发现');
  text('end',active ? 'UID 已匹配' : radio ? '设备已发现' : '等待发现');
  for(const b of $('nodes').children) { b.disabled=!nodes[b.dataset.slot] || busy; b.setAttribute('aria-pressed',String(b.dataset.slot===slot)); }
  for(const [id,prop] of [['tx','tx'],['rx','rx'],['txuid','tx_uid'],['rxuid','rx_uid']]) text(id,radio?.[prop] || '—');
  $('scan').disabled=busy || !ticket;
  $('bind').disabled=busy || !apiOK || !radio || !!state.selected;
  $('unbind').disabled=$('toggle').disabled=busy || !active || !apiOK;
  $('pulse').disabled=busy || !active || paused || !apiOK;
  text('echo',active && !paused && state.echo ? state.echo.slot+' 已回读 #'+state.echo.marker+'\n本机往返 '+f.local_rtt_ms+' ms · '+f.pulses+' 次' : '等待子机回读');
  text('toggle',paused?'恢复中继数据':'暂停中继数据');
  text('hint',feedback || (!radio ? '点击「发现设备」读取模拟收发端信息。' : active ? '两端 UID 已独立回读并匹配。' : state.selected ? '当前绑定 '+state.selected+'，换机前先解绑。' : '选择子机并点击绑定，比较两端 UID 回读。'));
  text('volume',active ? '已转发 '+state.relayed_frames+' 帧 · '+(state.relayed_bytes/1024).toFixed(1)+' KiB' : '当前端点无数据');
  text('frame',jpg ? (sample.source==='file'?'视频回放':'合成画面')+' · '+slot+' / #'+sample.number : paused && active ? '回传已暂停' : '等待数据');
  text('blank',paused && active ? '中继已暂停，当前无新帧' : active&&!f.video ? '图传已关闭' : sample&&!jpg?'没有有效图像':'尚无回传画面');
  $('pic').hidden=!jpg; $('blank').hidden=!!jpg;
  if(!jpg)$('pic').removeAttribute('src');
  if(sample && sample.number!==lastFrame) {
    if(jpg)$('pic').src='data:image/jpeg;base64,'+jpg;
    if(!f.telemetry)samples=[];
    if(Number.isFinite(sample.values.RQly)) samples.push(sample.values.RQly);
    if(samples.length>40) samples.shift();
    lastFrame=sample.number;
  } else if(!sample) { samples=[]; lastFrame=0; $('pic').removeAttribute('src'); }
  for(const [id,key,unit] of [['rq','RQly','%'],['tq','TQly','%'],['rssi','1RSS',' dBm'],['snr','RSNR',' dB']]) {
    const v=sample?.values[key]; text(id,Number.isFinite(v) ? v+unit : '—');
  }
  chart();
  $('events').replaceChildren(...(state.events||[]).slice().reverse().map(e=>{
    const li=document.createElement('li'); li.textContent=e.at+'　'+names[e.action]+'　'+(e.slot||''); return li;
  }));
}
for(const s of ['S01','S02','S03']) {
  const b=document.createElement('button'); b.dataset.slot=s; b.textContent=s;
  b.onclick=()=>{ slot=s; feedback=''; samples=[]; lastFrame=0; render(); }; $('nodes').append(b);
}
async function api(path, options={}) {
  const response=await fetch('/api/binding/'+path,{cache:'no-store',signal:AbortSignal.timeout(9500),...options});
  const data=await response.json();
  if(!response.ok) throw Error(data.error || '展台服务返回 '+response.status);
  return data;
}
let timer;
async function poll() {
  const rev=generation;
  try {
    const data=await api('state');
    if(rev!==generation) return;
    if(!apiOK) feedback='';
    state=data; ticket=data.ticket; apiOK=true; lastUpdate=performance.now();
  } catch(err) {
    if(rev!==generation) return;
    state={}; apiOK=false; feedback='采集已中断。'+err.message;
  }
  render(); timer=setTimeout(poll,apiOK && state.selected && !state.paused?180:520);
}
async function act(action) {
  if(busy) return;
  busy=true; generation++; clearTimeout(timer); feedback=''; render();
  try {
    const target=action==='scan'?null:slot;
    state=await api('action',{method:'POST',headers:{'Content-Type':'application/json','X-Exhibit':ticket},body:JSON.stringify({action,slot:target})});
    apiOK=true;lastUpdate=performance.now();
  } catch(err) {feedback=err.message;state={};apiOK=false;}
  finally { busy=false; render(); poll(); }
}
for(const key of ['scan','bind','unbind','pulse']) $(key).onclick=()=>act(key);
$('toggle').onclick=()=>act(state.paused?'resume':'pause');
for(const k of ['video','telemetry'])$(k).onclick=()=>act(k+(state.forwarding[k]?'_off':'_on'));
$('guide').onclick=()=>$('help').showModal();
window.addEventListener('resize',chart);
// Clear stale measurements if a worker stalls before the HTTP timeout.
let lastUpdate=performance.now();
setInterval(()=>{
  if(apiOK && performance.now()-lastUpdate>=3000){
    state={};apiOK=false;feedback='3 秒未收到新数据，已清空读数。';render();
  }
},250);
render(); poll();
