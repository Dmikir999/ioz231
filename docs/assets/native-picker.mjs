// iPhone uses a genuine HTML select, allowing WebKit to present its system picker.
 const iphonePicker=/iPhone|iPod/i.test(navigator.userAgent)&&/AppleWebKit/i.test(navigator.userAgent);
 export function nativePicker(button,id,label,options,change){
  if(!iphonePicker)return null;
  const host=button.parentElement,picker=document.createElement('select');
  picker.id=id;picker.setAttribute('aria-label',label);
  picker.style.cssText='position:absolute;inset:0 auto auto 0;width:44px;height:44px;opacity:0;z-index:2;cursor:pointer;font-size:16px;margin:0;padding:0;';
  // The host may be larger than the button; anchor the select to the button itself.
  button.style.position='relative';
  button.insertAdjacentElement('afterend',picker);
  const position=()=>{picker.style.left=button.offsetLeft+'px';picker.style.top=button.offsetTop+'px';picker.style.width=button.offsetWidth+'px';picker.style.height=button.offsetHeight+'px'};
  position();if(typeof ResizeObserver==='function'){const observer=new ResizeObserver(position);observer.observe(button);observer.observe(host)}window.addEventListener('resize',position,{passive:true});
  button.tabIndex=-1;button.setAttribute('aria-hidden','true');
  picker.replaceChildren(...options.map(([value,text])=>new Option(text,value)));
  picker.addEventListener('change',()=>change(picker.value));
  return picker;
 }
