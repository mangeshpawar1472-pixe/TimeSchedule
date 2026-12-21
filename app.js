
function $(s){return document.querySelector(s)}
document.querySelectorAll('.toast').forEach(function(t){setTimeout(function(){t.style.transition='.5s';t.style.opacity=0;setTimeout(function(){t.remove()},500)},4500)});
var m=$('.menu');if(m)m.onclick=function(){$('.side').classList.toggle('open')};
var th=localStorage.getItem('theme');if(th)document.documentElement.dataset.theme=th;
function toggleTheme(){var d=document.documentElement.dataset.theme==='dark'?'':'dark';document.documentElement.dataset.theme=d;localStorage.setItem('theme',d)}
document.querySelectorAll('[data-confirm]').forEach(function(a){a.addEventListener('click',function(e){if(!confirm(a.dataset.confirm))e.preventDefault()})});
document.querySelectorAll('form[data-loading]').forEach(function(f){f.addEventListener('submit',function(){$('.ov').classList.add('on')})});
document.querySelectorAll('[data-filter]').forEach(function(i){i.addEventListener('input',function(){var q=i.value.toLowerCase();document.querySelectorAll(i.dataset.filter+' tbody tr').forEach(function(r){r.style.display=r.textContent.toLowerCase().includes(q)?'':'none'})})});
