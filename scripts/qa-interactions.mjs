import { expect } from '@playwright/test';
import { FORM_ENDPOINT } from './qa-fixtures.mjs';

export async function runKeyboardAndFallback({fresh,finish,origin,out,check}) {
  const s=await fresh({width:390,height:844}), {page}=s;
  try {
    await page.goto(origin,{waitUntil:'networkidle'});
    await page.keyboard.press('Tab');
    const skip=page.getByRole('link',{name:/основному|содержимому|контенту/i});
    await expect(skip).toBeFocused();
    await page.keyboard.press('Enter');
    // Native fragment navigation can set the sequential focus start without
    // moving activeElement to a non-tabindex main. Verify the next Tab truly
    // enters main instead of imposing a particular tabindex implementation.
    if(!await page.getByRole('main').evaluate(e=>e===document.activeElement || e.contains(document.activeElement))) {
      await page.keyboard.press('Tab');
    }
    check('keyboard: skip link enters main',await page.getByRole('main').evaluate(e=>
      e===document.activeElement || e.contains(document.activeElement)));
    const menu=page.locator('.nav-menu'), summary=menu.locator('summary');
    await summary.focus(); await page.keyboard.press('Enter');
    await expect(menu).toHaveAttribute('open','');
    await page.keyboard.press('Tab');
    check('keyboard: menu Tab reaches navigation link',await menu.getByRole('navigation').evaluate(e=>e.contains(document.activeElement)));
    await page.keyboard.press('Escape');
    await expect(menu).not.toHaveAttribute('open');
    await expect(summary).toBeFocused();
    check('keyboard: Escape closes and returns focus',true);
    await page.keyboard.press('Space');
    await expect(menu).toHaveAttribute('open','');
    await page.keyboard.press('Space');
    await expect(menu).not.toHaveAttribute('open');
    check('keyboard: Space toggles disclosure',true);
    const faq=page.locator('#faq details').first(), faqSummary=faq.locator('summary');
    await faqSummary.focus(); await page.keyboard.press('Enter');
    await expect(faq).toHaveAttribute('open','');
    await page.keyboard.press('Space');
    await expect(faq).not.toHaveAttribute('open');
    check('keyboard: FAQ Enter/Space toggles',true);
    await page.screenshot({path:`${out}/keyboard.png`});
  } catch(e) { check('keyboard: complete interaction contract',false,e.message); }
  finally {await finish(s,'keyboard');}

  for(const width of [390,1440]) {
    const s=await fresh({width,height:900},'blocked',{javaScriptEnabled:false}), {page}=s;
    try {
      await page.goto(origin,{waitUntil:'networkidle'});
      await expect(page.getByRole('heading',{level:1})).toBeVisible();
      const form=page.getByRole('form',{name:'Форма заявки'});
      const markup=await form.evaluate(e=>({action:e.action,method:e.method,
        required:[...e.querySelectorAll('[required]')].map(e=>e.name).sort(),valid:e.checkValidity()}));
      check(`no-JS ${width}: native form preserved`,markup.action===FORM_ENDPOINT &&
        markup.method==='post' && !markup.valid &&
        JSON.stringify(markup.required)===JSON.stringify(['consent','name','phone']),markup);
      if(width<1000) {
        const price=page.getByRole('navigation',{name:'Основная навигация'}).getByRole('link',{name:'Цена',exact:true});
        // Progressive-enhancement markup may already expose navigation without JS.
        if(!await price.isVisible()) await page.locator('.nav-menu summary').click();
        await expect(price).toBeVisible();
      } else {
        await expect(page.getByRole('navigation',{name:'Основная навигация'}).getByRole('link',{name:'Цена',exact:true})).toBeVisible();
      }
      const faq=page.locator('#faq details').first();
      await faq.locator('summary').click();
      await expect(faq).toHaveAttribute('open','');
      await form.getByRole('button',{name:'Отправить заявку',exact:true}).click();
      check(`no-JS ${width}: invalid form stays local, no external form attempt`,page.url().startsWith(origin) &&
        !s.telemetry.blocked.some(r=>r.method==='POST'),s.telemetry.blocked);
      check(`no-JS ${width}: content/navigation/FAQ usable`,true);
      await page.screenshot({path:`${out}/no-js-${width}.png`,fullPage:true});
    } catch(e) {check(`no-JS ${width}: complete fallback contract`,false,e.message);}
    finally {await finish(s,`no-js-${width}`);}
  }
}
