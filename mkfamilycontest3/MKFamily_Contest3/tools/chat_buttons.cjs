const fs=require('fs'),vm=require('node:vm'),assert=require('node:assert/strict')
// Exercise static/chat.js event handlers using a small fake DOM and local API.
assert.match(process.env.LOCAL_DEMO||"",/^http:\/\/127\.0\.0\.1:\d+$/)
const ids = {};
class Elem {
 constructor(tag){this.tag=tag;this.children=[];this.classList={toggle(){}};this.isConnected=true;this.style={}}
 append(...items){for(const el of items){el.parent=this;this.children.push(el)}}
 replaceChildren(){this.children=[]}
 get lastElementChild(){return this.children.at(-1)}
 getBoundingClientRect(){return {height:100,top:30}}
 remove(){this.parent.children=this.parent.children.filter(n=>n!==this);this.isConnected=false}
 querySelector(tag){return this.children.find(el=>el.tag===tag)}
 focus(){}
}
const document={getElementById(id){return ids[id]??=new Elem('div')},createElement:t=>new Elem(t),
 querySelectorAll:()=>[],body:new Elem('body'),documentElement:{},createTreeWalker:()=>({nextNode:()=>false})};
const env={crypto:require('node:crypto'),sessionStorage:{getItem(){},setItem(){}},document,NodeFilter:{},requestAnimationFrame:f=>f(),navigator:{},fetch:(url,...arg)=>fetch(process.env.LOCAL_DEMO+url,...arg)};
vm.createContext(env);
const text=()=>ids.messages.lastElementChild.lastElementChild.textContent;
const click=async label=>{
 const button=ids.suggestions.children.find(el=>el.textContent===label);
 assert.ok(button,'missing '+label+': '+ids.suggestions.children.map(el=>el.textContent))
 await button.onclick();
 assert.equal(ids.send.disabled,false)
};
(async()=>{
 for(let i=0;i<60;i++){try{if((await env.fetch('/api/health')).ok)break}catch{}await new Promise(r=>setTimeout(r,100))}
 vm.runInContext(fs.readFileSync('static/chat.js','utf8'),env)
 await env.ask('Нас 6 человек, хотим бешбармак до 15000 ₸');assert.match(text(),/29 940/)
 await click('Увеличить бюджет');assert.match(text(),/До какой суммы/);assert.match(ids.msg.placeholder,/лимит/)
 await click('Бюджет 30 000 ₸');assert.match(text(),/Бешбармак/);assert.match(ids.budgetLine.textContent,/30\s000/)
 await click('1');assert.equal(ids['basket-count'].textContent,6);assert.match(ids.subtotal.textContent,/29\s940/)
 await env.ask('новйй заказ');assert.match(text(),/Начнём новый заказ/)
 await env.ask('Сәлем! Хочу что-нибудь азиатское, нас двое, до 7000 ₸');assert.match(text(),/5 980/)
 await env.ask('А без острого?');assert.match(text(),/неострые/)
 await env.ask('Ок, доставка к 19:00');assert.match(text(),/по городу/)
 await click('Город');assert.match(text(),/Картофель фри/)
 await click('Добавить за 7 170 ₸');assert.match(text(),/бесплатная/)
 await click('DEMO-1');assert.match(text(),/19:00/)
 await click('Картой');assert.match(text(),/Подтвердить/)
 await click('Да');assert.match(text(),/очередь оператора/);assert.match(ids.total.textContent,/7\s170/)
 await click('Статус заказа');assert.match(text(),/в очереди оператора/);assert.match(text(),/7 170/)
 await click('Новый заказ');assert.match(text(),/Начнём новый заказ/)
 await click('Заведения');assert.match(text(),/8 заведений/)
 await click('Адреса');assert.match(text(),/52а, 1 этаж/)
 await env.ask('а у второго?');assert.match(text(),/Wok Point/)
 await click('Меню Wok Point');assert.match(text(),/Wok Point/)
 await env.ask('новйй заказ');assert.match(text(),/Начнём новый заказ/)
 await env.ask('қазақша');assert.match(text(),/Қазақша/)
 await click('Мейрамханалар');assert.match(text(),/9 филиал/)
 await click('Мекенжайлар');assert.match(text(),/Keruen City/)
 await env.ask('екінші ше?');assert.match(text(),/Wok Point/)
 await click('Wok Point мәзірі');assert.match(text(),/Wok Point/)
 await env.ask('жаңа тапсырыс');assert.match(text(),/Жаңа тапсырыс/)
 await env.ask('6 адамға бесбармақ 15 000 теңге');assert.match(text(),/29 940/)
 await click('Бюджетті арттыру');assert.match(text(),/Қазіргі бюджет/)
 await env.ask('30 мың');assert.match(text(),/30 000/)
 await click('1');assert.match(text(),/29 940/)
 await env.ask('жаңа тапсырыс');assert.match(text(),/Жаңа тапсырыс/)
 await click('Сусындар');assert.match(text(),/Сусындар/)
 await click('Коктейльдер');assert.match(text(),/Единорог/)
 await click('Толығырақ 1');assert.match(text(),/таңқурай/)
 await env.ask('таксимнен цезарь берші , сосын сусынға милкшейк бар ма?');assert.match(text(),/милкшейк жоқ/)
 await click('Басқа сусындар');assert.match(text(),/Taksim Fast Food/)
 await click('Тапсырысқа оралу');assert.match(text(),/Цезарь/)
 console.log('RU and KK browser script simulation against running web app, checkout, budget and message controls OK')
})().catch(err=>{console.error(err);process.exitCode=1})
