const $=id=>document.getElementById(id), fmt=n=>new Intl.NumberFormat("ru-KZ").format(n)+" ₸";
let sid=sessionStorage.getItem("mk-session-v65");
if(!sid){sid=crypto.randomUUID?.()||Math.random().toString(36).slice(2)+Date.now();sessionStorage.setItem("mk-session-v65",sid);}
let busy=false, state={}, aiConfigured=false;
const messages=$("messages"), input=$("msg"), send=$("send");
function el(tag, cls, text){const node=document.createElement(tag);if(cls)node.className=cls;if(text!=null)node.textContent=text;return node;}
function addMessage(text,who){const wrap=el("div","message "+who);if(who==="bot")wrap.append(el("div","little-avatar","MK"));const bubble=el("div","bubble",text);bubble.append(el("div","time",new Date().toLocaleTimeString("ru-RU",{hour:"2-digit",minute:"2-digit"})));wrap.append(bubble);messages.append(wrap);
  // Show the first entry of a long answer even after quick replies resize the chat.
  requestAnimationFrame(()=>{
    if(messages.lastElementChild!==wrap||!wrap.isConnected)return;
    const box=messages.getBoundingClientRect(), row=wrap.getBoundingClientRect();
    if(who==="bot" && row.height>box.height-32){
      messages.scrollTop+=row.top-box.top-10;
    }else messages.scrollTop=messages.scrollHeight;
  });
  return wrap;
}
function suggestions(s){const choices={proposal:["Да","Нет","Меню"],upsell:["Да","Нет"],method:["Доставка","Самовывоз","Корзина"],zone:["Город","За город"],address:["DEMO-1","DEMO-2","Самовывоз"],time:["Как можно скорее"],payment:["Картой","Наличными"],confirm:["Да","Нет"],done:["Новый заказ"],people:["1","2","3","4"],budget:["5000","10000","15000"]};
const kz={proposal:["Иә","Жоқ","Мәзір"],upsell:["Иә","Жоқ"],method:["Жеткізу","Алып кету","Себет"],zone:["Қала","Қала сыртында"],address:["DEMO-1","DEMO-2","Алып кету"],time:["Тез"],payment:["Картамен","Қолма-қол"],confirm:["Иә","Жоқ"],done:["Жаңа тапсырыс"],people:["1","2","3","4"],budget:["5000","10000","15000"]};const box=$("suggestions");box.replaceChildren();let labels=(s.language==="kk"?kz:choices)[s.stage]||[];if(s.stage==="proposal"&&s.options?.length){labels=[...s.options.map(x=>String(x.number)),s.language==="kk"?"Басқа нұсқа":"Другие варианты",s.language==="kk"?"Мәзір":"Меню"]}if(s.quote&&s.stage==="proposal"){labels=[...s.options.map(x=>String(x.number)),s.language==="kk"?"Жоқ":"Нет"]}if(s.stage==="method")labels.push(...(s.language==="kk"?["Су бар ма?","Басқа нұсқа"]:["Есть вода?","Другой вариант"]));
if(s.stage==="intake"&&!labels.length)labels=s.language==="kk"?["Мейрамханалар","Мекенжайлар","Сусындар","Қандай роллдар бар?","Дөнер түрлері","Ерекше не бар?"]:["Заведения","Адреса","Напитки","Какие есть роллы?","Виды донеров","Что необычного?"];
if(s.quick_replies?.length)labels=s.quick_replies;
for(const label of labels){const b=el("button","",label);b.onclick=()=>ask(label);box.append(b);}}
function render(s){state=s;const list=$("basket-items");list.replaceChildren();const cart=s.cart||[];$("basket-count").textContent=cart.reduce((a,b)=>a+b.qty,0);
if(cart.length){const clear=el("button","",s.language==="kk"?"Себетті тазала":"Очистить корзину");clear.onclick=()=>ask(clear.textContent);list.append(clear)}if(!cart.length){list.className="empty";list.append(el("div","empty-icon","🛍"),el("strong","","Корзина пока пуста"),el("p","","Выбранные блюда появятся здесь после подтверждения."));}
else{list.className="";for(const it of cart){const row=el("div","basket-item"),desc=el("div");desc.append(el("b","",it.restaurant+" · "+it.name),el("small","",it.qty+" × "+fmt(it.price)));row.append(desc,el("span","item-price",fmt(it.price*it.qty)));const btn=el("button","","−");btn.title="Убрать одну позицию";btn.onclick=()=>ask("Убери "+it.name);row.append(btn);list.append(row)}}
$("subtotal").textContent=fmt(s.subtotal||0);$("delivery").textContent=s.delivery_from===null?"уточняется":(s.delivery_from===0?"бесплатно":"от "+fmt(s.delivery_from));$("total").textContent=(s.delivery_from>0?"от ":"")+fmt((s.subtotal||0)+(s.delivery_from||0));$("budgetLine").hidden=!s.budget;if(s.budget)$("budgetLine").textContent="Бюджет: "+fmt(s.budget)+" · осталось "+fmt(Math.max(0,s.budget-(s.subtotal||0)-(s.delivery_from||0)));$("budget-progress").hidden=!s.budget;if(s.budget)$("budget-fill").style.width=Math.min(100,100*((s.subtotal||0)+(s.delivery_from||0))/s.budget)+"%";$("ai-status").textContent=s.model_used?"ИИ распознал запрос · цены из базы":aiConfigured?"ИИ настроен · ответ по правилам":"База меню · режим правил";localize(s);suggestions(s);document.querySelectorAll(".lang button").forEach((b,i)=>b.classList.toggle("active",(s.language==="kk")===Boolean(i)));}
async function ask(text){if(busy||!text.trim())return;busy=true;send.disabled=true;input.value="";addMessage(text,"user");const typing=addMessage(state.language==="kk"?"Бір сәт…":"Секунду…","bot");try{const r=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({session_id:sid,message:text})});if(!r.ok)throw Error("HTTP "+r.status);const s=await r.json();typing.remove();addMessage(s.reply,"bot");render(s)}catch(e){typing.remove();addMessage(state.language==="kk"?"Серверге қосыла алмадым. Қайталап көріңіз.":"Не удалось подключиться к серверу. Попробуйте ещё раз.","bot")}finally{busy=false;send.disabled=false;input.focus()}}
$("composer").onsubmit=e=>{e.preventDefault();ask(input.value)};
document.querySelectorAll(".quick-btn").forEach(b=>b.onclick=async()=>{if(state.stage&&(state.stage!=="intake"||state.people||state.budget||state.menu_view?.length)){await ask("новый заказ");}await ask(b.dataset.text);});document.querySelectorAll("[data-lang]").forEach(b=>b.onclick=()=>ask(b.dataset.lang));$("reset").onclick=()=>ask("новый заказ");
fetch("/api/health").then(r=>r.json()).then(s=>{$("health").textContent=s.menu_items+" блюд · 8 ресторанов";aiConfigured=s.ai_configured;$("ai-status").textContent=s.ai_configured?"ИИ настроен · ожидает запрос":"База меню · режим правил";if(s.voice_configured&&navigator.mediaDevices&&window.MediaRecorder)$("voice").hidden=false}).catch(()=>$("health").textContent="Сервер недоступен");
fetch("/api/restaurants").then(r=>r.json()).then(list=>{$("restaurant-list").replaceChildren();const icons=["🥙","🥢","🍗","🥐","🍛","🍽️","🍲","☕"];list.forEach((r,i)=>{const b=el("button","rest-row");b.append(el("span","rest-logo",icons[i]),el("b","",r.name),el("i","open-dot"+(r.open?"":" closed")));b.title=r.open?"Открыт":"Закрыт";b.onclick=()=>ask("Хочу заказать из "+r.name);$("restaurant-list").append(b)})}).catch(()=>$("restaurant-list").textContent="Не удалось загрузить список");

let recorder=null,voiceStream=null,recordingTimer=null;
$("voice").onclick=async()=>{
  if(busy)return;
  if(recorder?.state==="recording"){recorder.stop();return}
  if(!confirm("Только тестовая запись: не называйте реальные адреса, имена и телефоны. Аудио будет отправлено в OpenAI для распознавания речи. Продолжить?"))return;
  const status=$("voice-status");status.hidden=false;
  try{
    voiceStream=await navigator.mediaDevices.getUserMedia({audio:true});
    recorder=new MediaRecorder(voiceStream);const chunks=[];
    recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
    recorder.onstop=async()=>{
      clearTimeout(recordingTimer);voiceStream.getTracks().forEach(t=>t.stop());
      $("voice").classList.remove("recording");status.textContent="Распознаю голосовое…";
      busy=true;send.disabled=true;
      try{
        const blob=new Blob(chunks,{type:recorder.mimeType||"audio/webm"});
        const res=await fetch("/api/voice?session_id="+encodeURIComponent(sid),{method:"POST",headers:{"Content-Type":blob.type,"X-Demo-Voice-Consent":"yes"},body:blob});
        const obj=await res.json();if(!res.ok)throw Error(obj.detail||"Не удалось распознать");
        input.value=obj.transcript;status.textContent="Проверьте распознанный текст и нажмите «Отправить». Заказ пока не изменён.";input.focus();
      }catch(e){status.textContent=String(e.message||"Распознавание недоступно. Напишите текст.")}
      finally{busy=false;send.disabled=false;recorder=null}
    };
    recorder.start();$("voice").classList.add("recording");status.textContent="Запись… нажмите микрофон, чтобы остановить (до 20 сек).";
    recordingTimer=setTimeout(()=>{if(recorder?.state==="recording")recorder.stop()},20000);
  }catch{if(voiceStream)voiceStream.getTracks().forEach(t=>t.stop());status.textContent="Микрофон недоступен. Введите запрос текстом."}
};

const uiLabels = {
 "Здравствуйте! 👋 Что вам по вкусу? Могу сравнить блюда, рассказать о начинке или подобрать ужин по бюджету.":"Сәлем! 👋 Қандай тағам ұнатасыз? Тағамдарды салыстырып, құрамын айтып, бюджетіңізге сай кешкі ас ұсынамын.",
 "Цены из базы MK Family · Итог подтверждает оператор":"Бағалар MK Family мәзірінен · Соңғы соманы оператор растайды",
 "Чат · Тестовый режим":"Чат · Сынақ режимі", "сейчас":"қазір", "MK Family · Консультант":"MK Family · Кеңесші",
 "Что хочется":"Бүгін не", "сегодня":"жегіңіз келеді", "Умный выбор еды":"Тағам таңдау",
 "Начать разговор":"Әңгімені бастау", "Ваш заказ":"Тапсырысыңыз", "Блюда":"Тағамдар","Доставка":"Жеткізу","Итого":"Барлығы","Бесплатная доставка":"Тегін жеткізу",
 "Рестораны":"Мейрамханалар","От 7 000 ₸ по городу":"Қала ішінде 7 000 ₸-ден","От 15 000 ₸ за город":"Қала сыртында 15 000 ₸-ден",
 "Панель оператора":"Оператор панелі","Азиатский ужин":"Азиялық кешкі ас","На двоих · до 10 000 ₸":"Екі адамға · 10 000 ₸ дейін",
 "Обед для команды":"Командаға түскі ас","12 человек · 40 000 ₸":"12 адам · 40 000 ₸","Десерты на двоих":"Екі адамға десерт","До 5 000 ₸":"5 000 ₸ дейін",
 "Заказ с предпочтениями":"Ерекше қалаулар","6 гостей · 2 без мяса":"6 адам · екеуіне етсіз","Быстрый заказ":"Жылдам тапсырыс",
 "Демо хакатона. Без реальных платежей и персональных данных.":"Хакатон демосы. Нақты төлемдер мен жеке деректер қолданылмайды.",
 "Расскажите о желаниях и бюджете. Сравним несколько наборов из 8 ресторанов MK Family, уложимся в бюджет и оформим тестовый заказ.":"Не жегіңіз келетінін және бюджетіңізді жазыңыз. MK Family желісіндегі 8 мейрамханадан лайықты тағамдар таңдап, сынақ тапсырысын рәсімдейміз."
};
const labels=[];
const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
while(walker.nextNode()){
 const n=walker.currentNode, k=n.data.trim();
 if(Object.hasOwn(uiLabels,k))labels.push([n,n.data,n.data.replace(k,uiLabels[k])]);
}
function localize(s){
 const kk=s.language==="kk";
 document.documentElement.lang=kk?"kk":"ru";
 for(const [node,ruText,kkText] of labels)node.data=kk?kkText:ruText;
 input.placeholder=s.awaiting_budget?(kk?"Жаңа сома немесе +5 000…":"Новый лимит или прибавка, например +5 000…"):kk?"Не жегіңіз келеді?":"Напишите, что хочется заказать…";
 $("health").textContent=kk?"763 тағам · 8 мейрамхана":"763 блюд · 8 ресторанов";
 if(!kk)return;
 $("ai-status").textContent=s.model_used?"Сұрауды ЖИ таныды · бағалар мәзірден":"Мәзір базасы · ережелер режимі";
 if(!s.cart?.length){
  $("basket-items").querySelector("strong").textContent="Себет бос";
  $("basket-items").querySelector("p").textContent="Таңдаған тағамдарыңыз осында көрінеді.";
 }
 $("delivery").textContent=s.delivery_from==null?"нақтыланады":s.delivery_from===0?"тегін":fmt(s.delivery_from)+" бастап";
 const cost=(s.subtotal||0)+(s.delivery_from||0);
 $("total").textContent=fmt(cost)+(s.delivery_from>0?" бастап":"");
 if(s.budget)$("budgetLine").textContent="Бюджет "+fmt(s.budget)+" · қалды "+fmt(Math.max(0,s.budget-cost));
}

suggestions({stage:"intake",language:"ru"});
