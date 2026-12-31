let token=localStorage.getItem("km_token"), me=null, currentVehicleId=null, allVehicles=[];
const $=id=>document.getElementById(id), money=n=>new Intl.NumberFormat("tr-TR",{style:"currency",currency:"TRY",maximumFractionDigits:0}).format(Number(n||0));
async function api(path,opts={}){let h=opts.headers||{};if(token)h.Authorization="Bearer "+token;if(opts.body)h["Content-Type"]="application/json";let r=await fetch(path,{...opts,headers:h});let d=await r.json().catch(()=>({detail:"Sunucu yanıtı okunamadı"}));if(!r.ok)throw Error(d.detail||"İşlem başarısız");return d}
async function login(){ $("error").textContent="";try{let d=await api("/api/login",{method:"POST",body:JSON.stringify({username:$("username").value,password:$("password").value})});token=d.token;me=d.user;localStorage.setItem("km_token",token);await load()}catch(e){$("error").textContent=e.message}}
function logout(){localStorage.removeItem("km_token");token=null;me=null;$("panel").hidden=true;$("login").hidden=false;$("who").textContent=""}
async function load(){try{me=await api("/api/me");$("login").hidden=true;$("panel").hidden=false;$("who").textContent=me.display_name;let d=await api("/api/dashboard");$("stock").textContent=d.stock_count;$("purchase").textContent=money(d.stock_purchase_total);$("expenses").textContent=money(d.expense_total);$("vehicleRows").innerHTML=d.vehicles.map(v=>`<tr><td><button class="link-button" type="button" onclick="openVehicle(${v.id})">${esc(v.plate)}</button></td><td>${esc(v.brand)} ${esc(v.model)} ${v.model_year||""}</td><td>${money(v.purchase_price)}</td><td>${money(v.sale_price)}</td><td>${money(v.listing_price)}</td><td>${esc(v.status)}</td></tr>`).join("")||'<tr><td colspan="6">Henüz araç kaydı yok.</td></tr>';$("auditBtn").hidden=me.role!=="manager";$("accountingBtn").hidden=me.role!=="manager";$("newVehicleBtn").hidden=me.role!=="manager";$("vpdate").value=new Date().toISOString().slice(0,10);await loadVehicles();await loadExpenses()}catch(e){logout()}}
async function loadVehicles(){
  allVehicles=await api("/api/vehicles");
  populateVehicleColorFilter(); renderVehicleRows();
  let d=await api("/api/dashboard"); $("stock").textContent=d.stock_count; $("purchase").textContent=money(d.stock_purchase_total);
}
function populateVehicleColorFilter(){
  const el=$("vehicleColorFilter"); if(!el)return; const selected=el.value;
  const colors=[...new Set(allVehicles.map(v=>String(v.color||"").trim()).filter(Boolean))].sort((a,b)=>a.localeCompare(b,"tr"));
  el.innerHTML='<option value="">Tüm renkler</option>'+colors.map(c=>'<option value="'+esc(c)+'">'+esc(c)+'</option>').join("");
  el.value=colors.includes(selected)?selected:""; el.onchange=renderVehicleRows;
}
function renderVehicleRows(){
  const filter=$("vehicleColorFilter")?.value||"";
  const rows=allVehicles.filter(v=>!filter||String(v.color||"").trim().toLocaleLowerCase("tr")===filter.toLocaleLowerCase("tr"));
  $("vehicleRows").innerHTML=rows.map(v=>`<tr><td><button class="link-button" type="button" onclick="openVehicle(${v.id})">${esc(v.plate)}</button></td><td>${esc(v.brand)} ${esc(v.model)} ${v.model_year||""}</td><td>${esc(v.color||"—")}</td><td>${money(v.purchase_price)}</td><td>${money(v.sale_price)}</td><td>${money(v.listing_price)}</td><td>${esc(v.status)}</td></tr>`).join("")||'<tr><td colspan="7">Bu renkte araç bulunamadı.</td></tr>';
}
function clearVehicleFilters(){const el=$("vehicleColorFilter");if(el)el.value="";renderVehicleRows();}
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
// Paket önerileri yalnızca seçilen marka + modele göre gösterilir.
// Listede bulunmayan paketler vtrim alanına serbestçe yazılabilir.
const modelTrimSuggestions = {
  'Volkswagen|Polo':['Trendline','Comfortline','Highline','Impression','Life','Style','R-Line','GTI'],
  'Volkswagen|Golf':['Midline Plus','Comfortline','Highline','R-Line','Life','Style','GTI','GTD','GTE','R'],
  'Volkswagen|Passat':['Trendline','Comfortline','Highline','Business','Elegance','R-Line'],
  'Volkswagen|Scirocco':['Sportline','R-Line','GT','GTI'],
  'Volkswagen|Jetta':['Trendline','Comfortline','Highline','Exclusive'],
  'Volkswagen|Tiguan':['Trendline','Comfortline','Highline','Elegance','R-Line','Life'],
  'Volkswagen|T-Roc':['Life','Style','R-Line','R'],
  'Volkswagen|T-Cross':['Life','Style','R-Line'],
  'Volkswagen|Touareg':['Atmosphere','Elegance','R-Line'],
  'BMW|1 Serisi':['Joy','Joy Plus','Sport Line','M Sport'],
  'BMW|2 Serisi':['Sport Line','Luxury Line','M Sport'],
  'BMW|3 Serisi':['Joy','Joy Plus','Luxury Line','Sport Line','M Sport'],
  'BMW|5 Serisi':['Comfort','Luxury Line','M Sport','M Sport Pro'],
  'BMW|X1':[' sDrive18i','sDrive20i','xLine','M Sport'],
  'BMW|X3':['sDrive','xDrive','xLine','M Sport'],
  'Mercedes-Benz|A Serisi':['Style','Progressive','AMG','AMG Line'],
  'Mercedes-Benz|C Serisi':['Style','Avantgarde','Exclusive','AMG','AMG Line'],
  'Mercedes-Benz|E Serisi':['Avantgarde','Exclusive','AMG','AMG Line'],
  'Mercedes-Benz|CLA':['Progressive','AMG','AMG Line'],
  'Mercedes-Benz|GLA':['Style','Progressive','AMG','AMG Line'],
  'Audi|A3':['Dynamic','Design','S line','Advanced'],
  'Audi|A4':['Design','Advanced','S line','Sport'],
  'Audi|A6':['Design','Advanced','S line','Sport'],
  'Audi|Q3':['Advanced','S line','Black Edition'],
  'Audi|Q5':['Advanced','S line','Sport'],
  'Renault|Clio':['Joy','Touch','Icon','Iconic','Evolution','Techno','Esprit Alpine'],
  'Renault|Megane':['Joy','Touch','Icon','Iconic','GT Line','Touch Plus'],
  'Renault|Megane Sedan':['Joy','Touch','Icon','Iconic','Touch Plus'],
  'Renault|Fluence':['Expression','Business','Privilege','Extreme'],
  'Renault|Symbol':['Joy','Touch','Icon'],
  'Fiat|Egea Sedan':['Easy','Urban','Lounge','Street','Mirror','Limited'],
  'Fiat|Egea Cross':['Street','Urban','Lounge','Limited'],
  'Fiat|500':['Pop','Lounge','Sport','Dolcevita'],
  'Toyota|Corolla':['Life','Dream','Flame','Passion','Passion X-Pack'],
  'Toyota|C-HR':['Flame','Passion','Passion X-Pack','Hybrid'],
  'Toyota|Yaris':['Life','Dream','Flame','Passion'],
  'Honda|Civic':['Elegance','Executive','Executive+','Eco'],
  'Honda|Jazz':['Dream','Elegance','Executive'],
  'Hyundai|i20':['Jump','Style','Elite','N Line'],
  'Hyundai|i10':['Jump','Style','Elite'],
  'Hyundai|Tucson':['Comfort','Prime','Elite','N Line'],
  'Hyundai|Bayon':['Jump','Style','Elite'],
  'Peugeot|208':['Active','Allure','GT','GT Line','Style'],
  'Peugeot|308':['Active','Allure','GT','GT Line'],
  'Peugeot|3008':['Active','Allure','GT','GT Line'],
  'Peugeot|2008':['Active','Allure','GT','GT Line'],
  'Opel|Corsa':['Edition','Elegance','GS Line','Ultimate'],
  'Opel|Astra':['Edition','Elegance','GS Line','Ultimate'],
  'Opel|Mokka':['Edition','GS Line','Ultimate'],
  'Ford|Focus':['Trend X','Titanium','ST-Line','Active','Style'],
  'Ford|Fiesta':['Trend','Titanium','ST-Line','Active'],
  'Ford|Puma':['Style','Titanium','ST-Line'],
  'Skoda|Octavia':['Elite','Premium','Prestige','Sportline','L&K'],
  'Skoda|Superb':['Elite','Premium','Prestige','Sportline','L&K'],
  'Skoda|Fabia':['Elite','Premium','Monte Carlo'],
  'Dacia|Duster':['Essential','Expression','Journey','Extreme','Prestige'],
  'Dacia|Sandero':['Essential','Expression','Stepway','Comfort'],
  'Kia|Sportage':['Cool','Elegance','Prestige','GT-Line'],
  'Kia|Rio':['Cool','Elegance','Prestige'],
  'Nissan|Qashqai':['Visia','Tekna','N-Connecta','Platinum','Platinum Premium'],
  'Nissan|Juke':['Visia','Tekna','N-Connecta','Platinum'],
  'Volvo|XC40':['Core','Plus','Ultimate','Inscription','R-Design'],
  'Volvo|XC60':['Core','Plus','Ultimate','Inscription','R-Design'],
  'Porsche|Cayenne':['Base','S','GTS','Turbo','E-Hybrid'],
  'Porsche|Macan':['Base','S','GTS','Turbo'],
  'Tesla|Model 3':['Standard Range','Long Range','Performance'],
  'Tesla|Model Y':['Standard Range','Long Range','Performance']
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
      fillOptions('trimOptions',[]);
    });
    model.addEventListener('change',()=>{
      $('vtrim').value='';
      const modelKey=brand.value+'|'+model.value;
      fillOptions('trimOptions',modelTrimSuggestions[modelKey]||[]);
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