const $=s=>document.querySelector(s)
const panel=$('dialog'), main=$('main')
let data,cart=[],editing='',category='全部',slot='',note='',timer,busy=false
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;')
const food=id=>data.menu.find(x=>x.id===id)
const total=()=>cart.reduce((v,x)=>v+x.qty*food(x.id).price,0)
const btn=(label,action,cls='')=>`<button type="button" class="${cls}" onclick="${action}">${label}</button>`
const options=(arr,v)=>arr.map(a=>`<option ${a===v?'selected':''}>${esc(a)}</option>`).join('')
function time(s){
  const d=new Date(s.replace(' ','T')+':00Z')
  d.setUTCMinutes(d.getUTCMinutes()+10)
  return s.slice(5)+' – '+d.toISOString().slice(11,16)
}
function toast(msg){
  const out=$('output') || document.createElement('output')
  ;(panel.open?panel:document.body).append(out)
  out.textContent=msg
  out.hidden=false
  clearTimeout(timer)
  timer=setTimeout(()=>out.hidden=true,3500)
}
async function refresh(){
  const res=await fetch('/state')
  if(!res.ok) throw Error('無法取得資料，請重新整理')
  data=await res.json()
  if(cart.some(x=>!food(x.id))){
    cart=cart.filter(x=>food(x.id))
    if(!cart.length)reset()
    if(panel.open)panel.close()
    render()
    toast('已從購物袋移除下架餐點，請重新確認')
  }
}
async function send(path,body,done){
  if(busy)return
  busy=true
  try{
    const r=await fetch('/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF':data.csrf},body:JSON.stringify(body)})
    if(!r.ok){
      toast(r.status===403?'請重新整理或重新登入':r.headers.get('Content-Type').includes('text/html')?'請檢查輸入內容':await r.text())
      await refresh()
      if(path==='order' && panel.open) basket()
      return
    }
    panel.close()
    await refresh()
    done?.()
    render()
  }catch(e){toast('連線異常，請先查看訂單再試')}
  finally{busy=false}
}
function modal(title,content,submit,label){
  panel.innerHTML=`<div class="row"><h2>${title}</h2>${btn('×','panel.close()','plain')}</div><form>${content}<button class="primary">${label}</button></form>`
  $('dialog form').onsubmit=e=>{e.preventDefault();submit(Object.fromEntries(new FormData(e.target)))}
  if(!panel.open)panel.showModal()
}
function auth(reg=false){
  modal(reg?'建立帳號':'歡迎回來',`${reg?'<label>姓名<input name="name" maxlength="30" required></label><label>聯絡電話<input name="contact" type="tel" maxlength="30" required></label>':''}
  <label>電子信箱<input name="email" type="email" required></label>
  <label>密碼<input name="password" type="password" placeholder="至少 8 碼" minlength="8" required></label>
  ${btn(reg?'已有帳號？登入':'第一次使用？註冊',`auth(${!reg})`,'plain')}`,v=>send(reg?'register':'login',v,()=>{
    if(data.user.role==='admin') location.hash='kitchen'
    else if(cart.length)basket()
  }),reg?'註冊並登入':'登入')
}
function render(){
  const admin=data.user?.role==='admin'
  $('#nav').innerHTML=`<a href="#menu">線上點餐</a>${data.user?`<a href="#orders">我的訂單</a>${admin?'<a href="#kitchen">店務管理</a>':''}${btn('登出',`send('logout',{},()=>{reset();location.hash='menu'})`,'plain')}`:btn('登入 / 註冊','auth()','plain')}
  ${btn(`購物袋　${cart.reduce((n,x)=>n+x.qty,0)}`,'basket()','dark')}`
  if(location.hash==='#kitchen'&&admin)return kitchen()
  if(location.hash==='#orders'&&data.user){
    main.innerHTML=`<h1>我的訂單</h1><p>每 10 秒自動更新 · 取餐時請出示訂單編號</p>`+orders(data.orders.filter(o=>o.email===data.user.email))
    return
  }
  const next=data.slots.find(s=>s.capacity>s.used)
  main.innerHTML=`<section class="hero"><small>●　SKIPLINE　 /　 CAMPUS KITCHEN</small>
  <h1>午休留給自己，<br>取餐不用排隊。</h1>
  <a href="#dishes">今天吃什麼　↘</a>
  <aside>最快取餐　<strong>${next?time(next.slot):'暫無空位'}</strong></aside></section>
  <section id="dishes"><div class="row"><h2>今日菜單<span>.</span></h2><div class="tabs"></div></div><div class="grid"></div></section>`
  dishes()
}
function dishes(){
  const cats=['全部',...new Set(data.menu.map(m=>m.category))]
  if(!cats.includes(category)) category='全部'
  $('.tabs').innerHTML=cats.map((c,i)=>btn(esc(c),`category=catsUI[${i}];dishes()`,category===c?'active':'plain')).join('')
  window.catsUI=cats
  $('.grid').innerHTML=data.menu.filter(x=>category==='全部'||x.category===category).map(x=>`
  <article><div class="photo"><img src="/static/${x.photo}.jpg" alt="${esc(x.name)}"><b>${esc(x.category)}</b></div>
  <h3>${esc(x.name)}</h3><p>${esc(x.description)}</p><div class="row"><strong>NT$ ${x.price}</strong>
  ${x.sold?'<button disabled>已售完</button>':btn('＋ 加入',`custom('${x.id}')`,'add')}</div></article>`).join('')
}
function custom(id,i=-1){
  const x=food(id),line=cart[i]
  modal(esc(x.name),`<img class="preview" src="/static/${x.photo}.jpg">
  <label>份數 · 每份 NT$ ${x.price}<input type="number" name="qty" value="${line?.qty||1}" min="1" max="20" required></label>
  <label>客製需求<input name="option" maxlength="60" value="${esc(line?.option)}" placeholder="${x.category==='飲品'?'例如少冰、無糖':'例如醬料分開、不加蔥'}"></label>`,v=>{
    const item={id,qty:+v.qty,option:v.option}
    if(i<0){cart.push(item);panel.close();toast('已加入購物袋');render()}
    else{cart[i]=item;basket();render()}
  },line?'更新餐點':'加入購物袋')
}
function reset(){cart=[];slot=note=editing=''}
function basket(){
  if(!cart.length){
    reset()
    modal('購物袋','<p>還沒有餐點，先去看看菜單吧。</p>',()=>{panel.close();location.hash='dishes'},'瀏覽菜單')
    return
  }
  const choices=data.slots.filter(s=>s.capacity>s.used || (editing&&data.orders.find(o=>o.id===editing)?.slot===s.slot))
  modal(editing?'修改訂單':'確認餐點',cart.map((x,i)=>`<div class="row line"><div>${esc(food(x.id).name)} × ${x.qty}<p>${esc(x.option)}</p></div>${btn('修改',`custom('${x.id}',${i})`,'plain')}${btn('移除',`cart.splice(${i},1);basket();render()`,'plain')}</div>`).join('')+`
  <label>取餐時間（台灣）<select name="slot" onchange="slot=this.value" required><option value="">${choices.length?'請選擇時段':'目前無空位'}</option>${choices.map(s=>`<option value="${s.slot}" ${s.slot===slot?'selected':''}>${time(s.slot)}　餘 ${s.capacity-s.used+(editing&&data.orders.find(o=>o.id===editing)?.slot===s.slot?1:0)} 單</option>`).join('')}</select></label>
  <label>訂單備註<input name="note" maxlength="160" oninput="note=this.value" value="${esc(note)}"></label>
  <p>取餐前 10 分鐘截止修改與取消，開始製作後即鎖定。請於校園餐廳 1F 付款取餐。</p>
  <h3>合計　NT$ ${total()}</h3>${editing?btn('放棄修改','reset();panel.close();render()','plain'):''}`,v=>{
    if(!data.user)return auth()
    send('order',{...v,id:editing,items:cart,expected:total()},()=>{reset();location.hash='orders';toast('訂單已送出')})
  },data.user?'確認送出':'登入後確認')
}
function edit(id){
  if(cart.length&&!confirm('以此訂單取代目前購物袋？'))return
  const o=data.orders.find(x=>x.id===id)
  if(o.items.some(x=>!food(x.id))){
    toast('訂單含已下架的品項，仍可保留或取消原訂單')
    return
  }
  editing=id;slot=o.slot;note=o.note;cart=structuredClone(o.items)
  location.hash='menu';render();basket()
}
function orders(rows,admin=false){
  const next={'待確認':'製作中','製作中':'可取餐','可取餐':'已完成'}
  return rows.map(o=>`<section class="box"><div class="row"><h3>${time(o.slot)}</h3><b>${o.status}</b></div>
  <p>#${o.id}　${admin?esc(o.name+' '+o.contact):''}</p>
  ${o.items.map(x=>`<div>${esc(x.name)} × ${x.qty}　${esc(x.option)}</div>`).join('')}
  <p>${esc(o.note)}</p><div class="row"><strong>NT$ ${o.total}</strong><div>
  ${admin&&next[o.status]?btn('更新為'+next[o.status],`send('admin/status',{id:'${o.id}',status:'${next[o.status]}'})`,'dark'):''}
  ${o.status==='待確認'&&(admin||o.slot>data.cutoff)?(admin?'':btn('修改',`edit('${o.id}')`))+btn('取消訂單',`if(confirm('確定取消？'))send('${admin?'admin/status':'order'}',{id:'${o.id}',cancel:true,status:'已取消'})`,'plain'):''}</div></div></section>`).join('')||'<p>目前沒有符合的訂單</p>'
}
let tab=0,search='',statusFilter='',period=''
function kitchen(){
  main.innerHTML=`<h1>店務管理</h1><div class="tabs">${['接單','菜單','時段'].map((n,i)=>btn(n,`tab=${i};kitchen()`,tab===i?'active':'plain')).join('')}</div><section id="list"></section>`
  const list=$('#list')
  if(tab===1){
    list.innerHTML=btn('＋ 新增餐點','dishForm()','dark')+data.menu.map(x=>`<div class="box row">${esc(x.name)}　$${x.price} ${x.sold?'已售完':''}<div class="tabs">${btn('編輯',`dishForm('${x.id}')`)}${btn('刪除',`deleteDish('${x.id}')`,'add')}</div></div>`).join('')
  }else if(tab===2){
    list.innerHTML=btn('＋ 新增時段','slotForm()','dark')+data.slots.map(x=>`<div class="box row">${time(x.slot)}　${x.used} / ${x.capacity} 單 ${btn('修改',`slotForm('${x.slot}',${x.capacity})`)}</div>`).join('')
  }else{
    list.innerHTML=`<div class="filters"><input placeholder="搜尋姓名、電話、單號" value="${esc(search)}" oninput="search=this.value;results()"><select onchange="statusFilter=this.value;results()"><option value="">全部狀態</option>${options(['待確認','製作中','可取餐','已完成','已取消'],statusFilter)}</select><select onchange="period=this.value;results()"><option value="">全部時段</option>${options([...new Set(data.orders.map(o=>o.slot))],period)}</select></div><div id="results"></div>`
    results()
  }
}
function results(){
  const rows=data.orders.filter(o=>(!period||period===o.slot)&&(!statusFilter||statusFilter===o.status)&&(o.name+o.contact+o.id).toLowerCase().includes(search.toLowerCase()))
  $('#results').innerHTML=`<p>共 ${rows.length} 筆 · 每 10 秒更新</p>`+orders(rows,true)
}
function deleteDish(id){
  const item=food(id)
  if(item && confirm(`確定刪除「${item.name}」（NT$ ${item.price}）？\n刪除後無法復原，已成立的訂單會保留。`)){
    send('admin/delete-menu',{id},()=>toast(`已刪除「${item.name}」`))
  }
}
function dishForm(id){
  const x=food(id)||{}
  modal(id?'編輯餐點':'新增餐點',`<label>品名<input name="name" required maxlength="35" value="${esc(x.name)}"></label>
  <label>分類<input name="category" maxlength="15" required value="${esc(x.category)}"></label>
  <label>描述<input name="description" maxlength="100" value="${esc(x.description)}"></label>
  <label>價格<input type="number" name="price" min="1" max="99999" required value="${esc(x.price)}"></label>
  <label>圖片<select name="photo">${['酪梨','吐司','炒飯','蔬菜','咖啡','冰茶'].map((n,i)=>`<option value="${i+1}" ${x.photo===i+1?'selected':''}>${n}</option>`).join('')}</select></label>
  <label><input type="checkbox" name="sold" ${x.sold?'checked':''}> 已售完</label>`,v=>send('admin/menu',{...v,id}),'儲存')
}
function slotForm(s='',cap=6){
  modal('取餐時段',`<label>開始時間 · 每 10 分鐘一格<input type="datetime-local" step="600" name="slot" value="${s.replace(' ','T')}" ${s?'readonly':''} required></label><label>接單上限 · 0 表示關閉<input name="capacity" type="number" min="0" max="100" value="${cap}" required></label>`,v=>send('admin/slot',v),'儲存')
}
onhashchange=()=>{render();if(location.hash==='#dishes')$('#dishes').scrollIntoView();else scrollTo(0,0)}
refresh().then(()=>{
  render()
  if(location.pathname==='/login'&&!data.user)auth()
}).catch(e=>main.textContent=e.message)
setInterval(async()=>{
  if(!panel.open&&!busy&&['#orders','#kitchen'].includes(location.hash)&&document.activeElement===document.body){
    await refresh()
    if(!panel.open&&!busy&&document.activeElement===document.body)render()
  }
},10000)
