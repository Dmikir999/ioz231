import {matchingGroups} from './groups.mjs';
const NS='http://www.w3.org/2000/svg';
export function createGroupPicker({$,getGroup,choose,push,onOpen=()=>{}}){
 const dialog=$('groupPicker'),back=$('groupBack'),search=$('groupSearch'),list=$('groupList'),status=$('groupStatus'),toggle=$('groupToggle');
 let required=false,busy=false;
 function render(){
  list.replaceChildren();
  for(const group of matchingGroups(search.value)){
   const button=document.createElement('button');button.type='button';button.dataset.group=group.id;button.disabled=busy;
   if(push){
    const row=document.createElement('div');row.className='group-row';
   const bell=document.createElement('button');bell.type='button';bell.dataset.bell=group.id;
   bell.setAttribute('aria-label','Уведомления о заменах для '+group.id);
   bell.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5.5 10a6.5 6.5 0 0 1 13 0c0 3.5 1 4.7 1.8 6.2.4.8 0 1.8-1 1.8H4.7c-1 0-1.4-1-1-1.8.8-1.5 1.8-2.7 1.8-6.2Z"/><path d="M10 21a3 3 0 0 0 4 0M12 2v1"/></svg>';
   bell.onclick=()=>push.toggle(group.id);
    row.append(button,bell);list.append(row);
   }else list.append(button);
   const label=document.createElement('span');label.textContent=group.id;
   const selected=!required&&getGroup()===group.id;
   button.append(label);
   if(selected){
    button.setAttribute('aria-current','true');
    const marker=document.createElement('span');marker.className='group-selected-label';marker.textContent='Выбрано';marker.setAttribute('aria-hidden','true');
    button.append(marker);continue;
   }
   const svg=document.createElementNS(NS,'svg');for(const [k,v] of Object.entries({viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':'1.8','stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':'true'}))svg.setAttribute(k,v);
   const path=document.createElementNS(NS,'path');path.setAttribute('d','m9 4 8 8-8 8');svg.append(path);button.append(svg);
  }
  push?.paint();
  if(!list.children.length&&!busy)status.textContent='Группа не найдена';
 }
 function close(){if(!busy&&!required)dialog.close()}
 function open(first=false){if(dialog.open)return;required=first;back.hidden=first;search.value='';status.textContent='';onOpen();render();dialog.showModal();toggle.setAttribute('aria-expanded','true');$('groupPickerTitle').focus({preventScroll:true})}
 dialog.addEventListener('click',event=>toggle.toggleAttribute('data-pointer-return',event.detail>0),true);
 toggle.addEventListener('blur',()=>toggle.removeAttribute('data-pointer-return'));
 dialog.addEventListener('cancel',e=>{e.preventDefault();close()});
 dialog.addEventListener('close',()=>{toggle.setAttribute('aria-expanded','false');toggle.focus({preventScroll:true})});
 toggle.addEventListener('click',()=>open());back.addEventListener('click',close);
 search.addEventListener('input',()=>{status.textContent='';render()});
 list.addEventListener('click',async event=>{
  const id=event.target.closest('button[data-group]')?.dataset.group;if(!id||busy)return;
  busy=true;search.disabled=true;back.disabled=true;status.textContent='Загрузка расписания…';dialog.setAttribute('aria-busy','true');render();
  try{await choose(id);required=false;dialog.close()}
  catch{status.textContent='Расписание этой группы пока недоступно. Попробуйте ещё раз или выберите другую группу.'}
  finally{dialog.removeAttribute('aria-busy');busy=false;search.disabled=false;back.disabled=false;render();if(dialog.open)list.querySelector('button[data-group="'+id+'"]')?.focus({preventScroll:true})}
 });
 return {open,isOpen:()=>dialog.open};
}
