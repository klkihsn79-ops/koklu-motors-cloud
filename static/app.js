let token=localStorage.getItem("km_token"), me=null, currentVehicleId=null;
const $=id=>document.getElementById(id), money=n=>new Intl.NumberFormat("tr-TR",{style:"currency",currency:"TRY",maximumFractionDigits:0}).format(Number(n||0));
async function api(path,opts={}){let h=opts.headers||{};if(token)h.Authorization="Bearer "+token;if(opts.body)h["Content-Type"]="application/json";let r=await fetch(path,{...opts,headers:h});let d=await r.json().catch(()=>({detail:"Sunucu yanıtı okunamadı"}));if(!r.ok)throw Error(d.detail||"İşlem başarısız");return d}
async function login(){ $("error").textContent="";try{let d=await api("/api/login",{method:"POST",body:JSON.stringify({username:$("username").value,password:$("password").value})});token=d.token;me=d.user;localStorage.setItem("km_token",token);await load()}catch(e){$("error").textContent=e.message}}
function logout(){localStorage.removeItem("km_token");token=null;me=null;$("panel").hidden=true;$("login").hidden=false;$("who").textContent=""}
async function load(){try{me=await api("/api/me");$("login").hidden=true;$("panel").hidden=false;$("who").textContent=me.display_name;let d=await api("/api/dashboard");$("stock").textContent=d.stock_count;$("purchase").textContent=money(d.stock_purchase_total);$("expenses").textContent=money(d.expense_total);$("vehicleRows").innerHTML=d.vehicles.map(v=>`<tr><td><button class="link-button" type="button" onclick="openVehicle(${v.id})">${esc(v.plate)}</button></td><td>${esc(v.brand)} ${esc(v.model)} ${v.model_year||""}</td><td>${money(v.purchase_price)}</td><td>${money(v.sale_price)}</td><td>${money(v.listing_price)}</td><td>${esc(v.status)}</td></tr>`).join("")||'<tr><td colspan="6">Henüz araç kaydı yok.</td></tr>';$("auditBtn").hidden=me.role!=="manager";$("accountingBtn").hidden=me.role!=="manager";$("newVehicleBtn").hidden=me.role!=="manager";$("vpdate").value=new Date().toISOString().slice(0,10);await loadVehicles();await loadExpenses()}catch(e){logout()}}
async function loadVehicles(){let rows=await api("/api/vehicles");$("vehicleRows").innerHTML=rows.map(v=>`<tr><td><button class="link-button" type="button" onclick="openVehicle(${v.id})">${esc(v.plate)}</button></td><td>${esc(v.brand)} ${esc(v.model)} ${v.model_year||""}</td><td>${money(v.purchase_price)}</td><td>${money(v.sale_price)}</td><td>${money(v.listing_price)}</td><td>${esc(v.status)}</td></tr>`).join("")||'<tr><td colspan="6">Henüz araç kaydı yok.</td></tr>';let d=await api("/api/dashboard");$("stock").textContent=d.stock_count;$("purchase").textContent=money(d.stock_purchase_total)}
function toggleVehicleForm(force){const f=$("vehicleForm");f.hidden=typeof force==="boolean"?!force:!f.hidden;$("vehicleError").textContent=""}
async function addVehicle(e){e.preventDefault();$("vehicleError").textContent="";try{await api("/api/vehicles",{method:"POST",body:JSON.stringify({plate:$("vplate").value,brand:$("vbrand").value,model:$("vmodel").value,trim:$("vtrim").value,model_year:$("vyear").value?Number($("vyear").value):null,transmission:$("vtrans").value,color:$("vcolor").value,fuel_type:$("vfuel").value,purchase_price:Number($("vpurchase").value),listing_price:Number($("vlisting").value||0),purchase_date:$("vpdate").value,notes:$("vnotes").value})});$("vehicleForm").reset();$("vpdate").value=new Date().toISOString().slice(0,10);toggleVehicleForm(false);await loadVehicles();alert("Araç başarıyla kaydedildi.")}catch(err){$("vehicleError").textContent=err.message}}
function esc(s){return String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function showTab(id,b){["vehicles","expensesTab","accountingTab","auditTab"].forEach(x=>$(x).hidden=x!==id);document.querySelectorAll("nav button").forEach(x=>x.classList.remove("active"));b.classList.add("active");if(id==="auditTab")loadAudit();if(id==="accountingTab")loadAccounting()}
async function loadExpenses(){let rows=await api("/api/expenses");$("expenseRows").innerHTML=rows.map(x=>`<p>${esc(x.expense_date)} • ${esc(x.expense_type)} • ${money(x.amount)} • ${esc(x.payer)} ${x.plate?"• "+esc(x.plate):""}</p>`).join("")||"Henüz masraf yok."}
async function addExpense(e){e.preventDefault();try{await api("/api/expenses",{method:"POST",body:JSON.stringify({expense_type:$("etype").value,amount:Number($("amount").value),payer:$("payer").value,payment_method:$("method").value,expense_date:$("edate").value,description:$("edesc").value})});$("expenseForm").reset();await loadExpenses();alert("Masraf kaydedildi.")}catch(err){alert(err.message)}}
async function loadAudit(){try{let rows=await api("/api/audit");$("auditRows").innerHTML=rows.map(x=>`<p>${esc(x.created_at)} • <b>${esc(x.username)}</b> • ${esc(x.action)} • ${esc(JSON.stringify(x.detail))}</p>`).join("")}catch(e){alert(e.message)}}
if(token)load();$("edate").value=new Date().toISOString().slice(0,10);

// Köklü Motors araç kataloğu: marka -> model önerileri, paketler düzenlenebilir.
let vehicleCatalog = {};
const commonTrimSuggestions = {
  'BMW':['Joy','Joy Plus','Sport Line','Luxury Line','M Sport','M Performance','xLine','Advantage','Premium','First Edition'],
  'Mercedes-Benz':['Style','Progressive','AMG','AMG Line','Avantgarde','Exclusive','Premium','AMG Premium'],
  'Audi':['Base','Advanced','S line','Design','Sport','Business','Black Edition'],
  'Volkswagen':['Trendline','Comfortline','Highline','R-Line','Life','Style','Elegance','GTI','GTX'],
  'Renault':['Joy','Touch','Icon','Iconic','Touch Plus','Evolution','Techno','Esprit Alpine'],
  'Fiat':['Easy','Urban','Lounge','Street','Cross','Limited','Mirror'],
  'Toyota':['Vision','Dream','Flame','Passion','Passion X-Pack','Hybrid','Adventure'],
  'Hyundai':['Jump','Style','Elite','Prime','N Line','Smart','Progressive'],
  'Peugeot':['Active','Allure','GT','GT Line','Style','Premium'],
  'Opel':['Edition','Elegance','GS Line','GS','Ultimate','Elegance'],
  'Ford':['Trend','Titanium','ST-Line','Active','Style','Vignale','Wildtrak'],
  'Honda':['Elegance','Executive','Executive+','Dream','Eco'],
  'Skoda':['Elite','Premium','Prestige','Style','Sportline','L&K','Ambition'],
  'Dacia':['Essential','Expression','Journey','Extreme','Prestige'],
  'Kia':['Cool','Elegance','Prestige','GT-Line','Concept','Feel'],
  'Nissan':['Visia','Tekna','N-Connecta','Platinum','Platinum Premium'],
  'Volvo':['Core','Plus','Ultimate','Inscription','Momentum','R-Design'],
  'Porsche':['Base','S','GTS','Turbo','Turbo S','4','4S','E-Hybrid'],
  'Tesla':['Standard Range','Long Range','Performance']
};
function fillOptions(id, values){const el=$(id); if(!el)return; el.innerHTML=values.map(v=>`<option value="${esc(v)}"></option>`).join('');}
function fillSelect(id, values, placeholder){const el=$(id);if(!el)return;el.innerHTML='<option value="">'+esc(placeholder)+'</option>'+values.map(v=>'<option value="'+esc(v)+'">'+esc(v)+'</option>').join('');}
async function initVehicleCatalog(){
  try {
    const r=await fetch('/static/vehicle-catalog.json',{cache:'no-store'});
    if(!r.ok) throw Error('Katalog dosyası yüklenemedi');
    vehicleCatalog=await r.json();
    const brand=$('vbrand'), model=$('vmodel');
    fillSelect('vbrand',Object.keys(vehicleCatalog).sort((a,b)=>a.localeCompare(b,'tr')),'Marka seçiniz');
    model.disabled=true;
    brand.addEventListener('change',()=>{
      const key=brand.value;
      const models=key?(vehicleCatalog[key]||[]):[];
      fillSelect('vmodel',models,key?'Model seçiniz':'Önce marka seçiniz');
      model.disabled=!key;
      $('vtrim').value='';
      const trims=commonTrimSuggestions[key]||['Base','Comfort','Premium','Sport','Limited'];
      fillOptions('trimOptions',trims);
    });
    const currentYear=new Date().getFullYear();
    $('vyear').max=String(currentYear);
    fillOptions('yearOptions',Array.from({length:currentYear-1979},(_,i)=>String(currentYear-i)));
    fillOptions('trimOptions',[]);
  } catch(err){console.warn('Araç kataloğu yüklenemedi:',err);}
}
initVehicleCatalog();


async function openVehicle(id){
  try{
    const d=await api(`/api/vehicles/${id}`), v=d.vehicle;
    currentVehicleId=Number(id);
    $("detailDate").value=new Date().toISOString().slice(0,10);
    $("vehicles").querySelector(".tablewrap").hidden=true;
    $("vehicleForm").hidden=true;
    $("vehicleDetail").hidden=false;
    $("detailTitle").textContent=`${v.plate} • ${v.brand} ${v.model}`;
    const fields=[['Plaka',v.plate],['Marka',v.brand],['Model',v.model],['Paket',v.trim],['Model yılı',v.model_year],['Vites',v.transmission],['Renk',v.color],['Yakıt',v.fuel_type],['Alış tarihi',v.purchase_date],['Durum',v.status],['Alış fiyatı',money(v.purchase_price)],['İlan fiyatı',money(v.listing_price)],['Satış fiyatı',money(v.sale_price)],['Açıklama',v.notes]];
    $("detailInfo").innerHTML=fields.map(([k,val])=>`<div><small>${esc(k)}</small><b>${esc(val??'—')}</b></div>`).join('');
    $("detailExpenseTotal").innerHTML=`<p><b>Toplam araç masrafı: ${money(d.expense_total)}</b> · Alış + masraf: ${money(d.stock_cost_total)}</p>`;
    $("detailExpenses").innerHTML=d.expenses.map(x=>`<p>${esc(x.expense_date)} · ${esc(x.expense_type)} · ${money(x.amount)} · Ödeyen: ${esc(x.payer)} · ${esc(x.payment_method)}${x.description?' · '+esc(x.description):''}</p>`).join('')||'<p>Bu araca ait masraf kaydı yok.</p>';
  }catch(e){alert(e.message)}
}
function closeVehicleDetail(){ currentVehicleId=null; $("vehicleDetail").hidden=true; $("vehicles").querySelector(".tablewrap").hidden=false; }
async function addVehicleExpense(e){
  e.preventDefault();
  $("detailExpenseError").textContent="";
  if(!currentVehicleId){$("detailExpenseError").textContent="Önce bir araç seçmelisiniz.";return;}
  try{
    await api("/api/expenses",{method:"POST",body:JSON.stringify({vehicle_id:currentVehicleId,expense_type:$("detailEtype").value,amount:Number($("detailAmount").value),payer:$("detailPayer").value,payment_method:$("detailMethod").value,expense_date:$("detailDate").value,description:$("detailDescription").value})});
    $("vehicleExpenseForm").reset();
    $("detailDate").value=new Date().toISOString().slice(0,10);
    await openVehicle(currentVehicleId);
    alert("Araç masrafı kaydedildi.");
  }catch(err){$("detailExpenseError").textContent=err.message;}
}

async function loadAccounting(){if(me.role!=="manager")return;try{let p=await api("/api/accounting/partners");$("partnerLedgerRows").innerHTML=p.map(x=>"<p><b>"+esc(x.display_name)+"</b> • Bakiye: "+money(x.balance)+" • "+x.transaction_count+" hareket</p>").join("");let c=await api("/api/accounting/company");$("companyBalances").innerHTML=c.balances.map(x=>"<p><b>"+esc(x.account)+"</b>: "+money(x.balance)+"</p>").join("")||"Henüz kasa/banka hareketi yok.";$("companyTxnRows").innerHTML=c.transactions.map(x=>"<p>"+esc(x.txn_date)+" • "+esc(x.account)+" • "+esc(x.direction)+" • "+money(x.amount)+" • "+esc(x.description)+"</p>").join("");$("ptDate").value=$("ctDate").value=new Date().toISOString().slice(0,10)}catch(e){alert(e.message)}}
async function addPartnerTxn(e){e.preventDefault();try{await api("/api/accounting/partners",{method:"POST",body:JSON.stringify({partner_username:$("ptPartner").value,direction:$("ptDirection").value,amount:Number($("ptAmount").value),account:$("ptAccount").value,txn_date:$("ptDate").value,description:$("ptDescription").value})});$("partnerTxnForm").reset();await loadAccounting();alert("Ortak cari hareketi kaydedildi.")}catch(err){alert(err.message)}}
async function addCompanyTxn(e){e.preventDefault();try{await api("/api/accounting/company",{method:"POST",body:JSON.stringify({direction:$("ctDirection").value,account:$("ctAccount").value,amount:Number($("ctAmount").value),txn_date:$("ctDate").value,description:$("ctDescription").value})});$("companyTxnForm").reset();await loadAccounting();alert("Şirket hesap hareketi kaydedildi.")}catch(err){alert(err.message)}}