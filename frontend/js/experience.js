'use strict';
(() => {
 const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
 const toast=(message)=>{const t=$('#toast');if(!t)return;t.textContent=message;t.hidden=false;clearTimeout(window.__toastTimer);window.__toastTimer=setTimeout(()=>t.hidden=true,3600)};
 window.showToast=toast;
 const titles={inicio:'Descubre tu esencia',asesor:'Tu asesoría de imagen',perfil:'Tu espacio personal',auth:'Accede a tu asesoría'};
 const nav=$$('.side-link');
 const syncView=()=>{const active=$$('[data-vista]').find(x=>!x.hidden);if(!active)return;const id=active.dataset.vista;nav.forEach(b=>b.classList.toggle('active',b.dataset.ir===id));$('#pageTitle').textContent=titles[id]||'ESENCIA';};
 const observer=new MutationObserver(syncView);$$('[data-vista]').forEach(s=>observer.observe(s,{attributes:true,attributeFilter:['hidden']}));
 syncView();
 const themeButtons=$$('[data-theme-value]');
 const setTheme=t=>{document.documentElement.dataset.tema=t;try{localStorage.setItem('tema',t)}catch{};themeButtons.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.themeValue===t)))};
 themeButtons.forEach(b=>b.addEventListener('click',()=>setTheme(b.dataset.themeValue)));
 setTheme(document.documentElement.dataset.tema||'claro');
 const dialog=$('#commandDialog'), input=$('#commandInput'), commands=$$('#commandList [data-command]');
 const open=()=>{if(!dialog)return;dialog.showModal();input.value='';filter('');input.focus()};
 const close=()=>dialog?.close();
 $('#commandTrigger')?.addEventListener('click',open);$('#closeCommand')?.addEventListener('click',close);
 function filter(q){let first=null;commands.forEach(b=>{const show=b.textContent.toLowerCase().includes(q.toLowerCase());b.hidden=!show;if(show&&!first)first=b});commands.forEach(b=>b.setAttribute('aria-selected','false'));first?.setAttribute('aria-selected','true')}
 input?.addEventListener('input',()=>filter(input.value));
 input?.addEventListener('keydown',e=>{const shown=commands.filter(b=>!b.hidden),i=shown.findIndex(b=>b.getAttribute('aria-selected')==='true');if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();shown.forEach(b=>b.setAttribute('aria-selected','false'));const n=shown[(i+(e.key==='ArrowDown'?1:-1)+shown.length)%shown.length];n?.setAttribute('aria-selected','true')}if(e.key==='Enter'){e.preventDefault();shown.find(b=>b.getAttribute('aria-selected')==='true')?.click()}});
 commands.forEach(b=>b.addEventListener('click',()=>{const view=b.dataset.command;close();document.querySelector('[data-ir="'+view+'"]')?.click()}));
 document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();open()}if(e.key==='Escape'){document.querySelectorAll('details[open]').forEach(d=>d.open=false)}});
 document.querySelectorAll('[data-ir]').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('.side-link').forEach(n=>n.classList.toggle('active',n.dataset.ir===b.dataset.ir));document.querySelectorAll('details[open]').forEach(d=>d.open=false)}));
 document.querySelectorAll('[data-ck]').forEach(b=>b.addEventListener('click',()=>{try{localStorage.setItem('cookies','necessary')}catch{};$('#cookies').hidden=true;toast('Preferencias guardadas. Solo usamos almacenamiento necesario.')}));
 const logout=$('#btnSalir'),logoutMenu=$('#btnSalirMenu');if(logoutMenu&&logout){logoutMenu.hidden=false;logoutMenu.addEventListener('click',()=>logout.click())}
})();
