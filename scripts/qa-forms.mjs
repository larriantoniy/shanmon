import { expect } from '@playwright/test';
import { ERROR_MODES, FORM_ENDPOINT } from './qa-fixtures.mjs';

const fieldNames = ['source','subject','name','phone','request_type','message','consent'];
const synthetic = { name:'QA SYNTHETIC', phone:'+0 (000) 000-00-00', message:'LOCAL QA FIXTURE — DO NOT SEND' };

export async function runForms({ fresh, finish, origin, out, results, check }) {
  for (const mode of ['legacy-invalid-phone','invalid','whitespace-name','whitespace-phone','missing-consent','success','delayed-double',
    ...ERROR_MODES,'retry']) {
    const s = await fresh({width:390,height:844}, mode), {page}=s;
    const prefix=`form ${mode}`;
    try {
      await page.goto(origin,{waitUntil:'networkidle'});
      const form=page.getByRole('form',{name:'Форма заявки'});
      // Same submit control changes its accessible name with transport state.
      const submit=form.getByRole('button',{name:/^(Отправить заявку|Отправляем…|Повторить отправку|Заявка отправлена)$/});
      const name=form.getByRole('textbox',{name:'Имя',exact:true});
      const phone=form.getByRole('textbox',{name:'Телефон',exact:true});
      const message=form.getByRole('textbox',{name:'Комментарий',exact:true});
      const consent=form.getByRole('checkbox');
      await expect(form).toHaveAttribute('data-state','idle');
      const markup=await form.evaluate(e=>({
        action:e.action,method:e.method,names:[...e.elements].filter(e=>e.name).map(e=>e.name).sort(),
        required:[...e.elements].filter(e=>e.required).map(e=>e.name).sort()
      }));
      check(`${prefix}: original endpoint and fields`, markup.action===FORM_ENDPOINT &&
        markup.method==='post' && JSON.stringify(markup.names)===JSON.stringify([...fieldNames].sort()) &&
        JSON.stringify(markup.required)===JSON.stringify(['consent','name','phone']), markup);
      if(mode!=='invalid') {
        await name.fill(mode==='whitespace-name'?'   ':synthetic.name);
        await phone.fill(mode==='whitespace-phone'?'   ':synthetic.phone);
        await message.fill(synthetic.message);
        if(mode!=='missing-consent') await consent.check();
      }
      if(mode==='legacy-invalid-phone') {
        await phone.fill('abc');
        check('form: malformed phone rejected',await form.evaluate(e=>!e.checkValidity()),
          {criterion:'Exact BEFORE: checkValidity rejects abc',contractNote:'No invented rigid phone regex is required by approved implementation.'});
        continue;
      }
      // Clock is installed AFTER loading the page, BEFORE submission. App timers
      // are accelerated only for deterministic timeout/no-auto-retry assertions.
      await page.clock.install();
      if(['invalid','whitespace-name','whitespace-phone','missing-consent'].includes(mode)) {
        await submit.click();
        await page.clock.fastForward(60_000);
        check(`${prefix}: no POST`,s.telemetry.posts.length===0,s.telemetry.posts.length);
        const invalid=await form.evaluate(e=>[...e.querySelectorAll('input,textarea,select')].filter(e=>
          !e.validity.valid || e.getAttribute('aria-invalid')==='true').map(e=>({
            name:e.name,describedBy:e.getAttribute('aria-describedby'),
            descriptionExists:!!e.getAttribute('aria-describedby')?.split(/\s+/).every(id=>document.getElementById(id))
          })));
        check(`${prefix}: validation identifies invalid field`,invalid.length>0,invalid);
        // A labelled, focused error summary need not itself have role=alert;
        // the separate live status handles transport announcements.
        const summary=await page.getByRole('heading',{name:'Проверьте поля заявки',exact:true}).evaluate(e=>
          e.parentElement.contains(document.activeElement));
        check(`${prefix}: error summary receives focus`,summary);
        check(`${prefix}: inline validation associated`,invalid.some(e=>e.descriptionExists),invalid);
      } else {
        if(mode==='delayed-double') {
          // Two activations in one task plus an implicit Enter while the response
          // is held. Guard must work before any asynchronous continuation.
          const immediate=await submit.evaluate(b=>{
            b.click(); const disabled=b.disabled; b.click();
            return {disabled,state:b.form.dataset.state,busy:b.form.getAttribute('aria-busy')};
          });
          check(`${prefix}: synchronous guard`,immediate.disabled && immediate.state==='submitting' && immediate.busy==='true',immediate);
          await expect.poll(()=>s.telemetry.posts.length).toBe(1);
          await phone.focus(); await page.keyboard.press('Enter');
          await page.clock.runFor(100);
          check(`${prefix}: one pending request`,s.telemetry.posts.length===1,s.telemetry.posts.length);
          check(`${prefix}: original duplicate guard goal`,immediate.disabled &&
            immediate.state==='submitting' && s.telemetry.posts.length===1,{immediate,posts:s.telemetry.posts.length});
          check(`${prefix}: no success before acknowledgement`,await form.getAttribute('data-state')==='submitting');
          await expect(submit).toBeDisabled();
          check(`${prefix}: loading feedback live`,await page.locator('[role=status],[aria-live=polite]').evaluateAll(es=>es.some(e=>e.textContent.trim())));
          await page.screenshot({path:`${out}/form-${mode}.pending.png`});
          s.fixtureGate.release();
        } else await submit.click();
        await expect.poll(()=>s.telemetry.posts.length).toBe(1);
        if(mode==='timeout') await page.clock.fastForward(120_000);
        const isSuccess=['success','delayed-double'].includes(mode);
        await expect(form).toHaveAttribute('data-state',isSuccess?'success':'error');
        check(`${prefix}: state transition`,true);
        check(`${prefix}: stays local, no native navigation`,page.url().startsWith(origin) &&
          s.telemetry.posts.every(p=>p.resourceType==='fetch' || p.resourceType==='xhr'),s.telemetry.posts);
        check(`${prefix}: exact JSON request contract`,s.telemetry.posts.every(p=>
          p.accept?.includes('application/json') && p.syntheticFieldsValid),s.telemetry.posts);
        check(`${prefix}: visible live feedback`,await page.locator('[role=status],[role=alert],[aria-live]').evaluateAll(es=>
          es.some(e=>e.textContent.trim() && e.getBoundingClientRect().height>0)));
        check(`${prefix}: original feedback goal`,page.url().startsWith(origin) &&
          await page.locator('[role=status],[role=alert]').count()>0,{url:page.url(),fixture:mode});
        const feedback=(await page.locator('[role=status],[role=alert],[aria-live]').allTextContents()).join('\n');
        check(`${prefix}: acknowledgement determines success message`,isSuccess ?
          /заявка отправлена/i.test(feedback) : !/заявка отправлена/i.test(feedback),feedback);
        await page.screenshot({path:`${out}/form-${mode}.${isSuccess?'success':'error'}.png`});
        if(!isSuccess) {
          check(`${prefix}: user data and consent preserved`,await name.inputValue()===synthetic.name &&
            await phone.inputValue()===synthetic.phone && await message.inputValue()===synthetic.message &&
            await consent.isChecked());
          await expect(submit).toBeEnabled();
          if(['network-error','timeout'].includes(mode)) {
            const text=await page.locator('[role=status],[role=alert],[aria-live]').allTextContents();
            check(`${prefix}: outcome ambiguity explained`,text.some(t=>/не удалось подтвердить/i.test(t)) &&
              !text.some(t=>/не отправлен[аоы]?/i.test(t)),text);
          }
          await page.clock.fastForward(60_000);
          check(`${prefix}: no automatic retry/fallback`,s.telemetry.posts.length===1,s.telemetry.posts.length);
          if(mode==='retry') {
            await submit.click();
            await expect(form).toHaveAttribute('data-state','success');
            check(`${prefix}: explicit manual retry succeeds`,s.telemetry.posts.length===2,s.telemetry.posts.length);
          }
        } else {
          await form.evaluate(e=>e.requestSubmit(e.querySelector('[type=submit]')));
          await page.clock.fastForward(60_000);
          check(`${prefix}: success cannot silently resubmit`,s.telemetry.posts.length===1,s.telemetry.posts.length);
          const newRequest=page.getByRole('button',{name:/Новая заявка/i});
          await expect(newRequest).toBeVisible();
          await newRequest.click();
          await expect(form).toHaveAttribute('data-state','idle');
          check(`${prefix}: explicit new request restores idle`,true);
        }
      }
      check(`${prefix}: no JS exceptions`,s.telemetry.pageErrors.length===0,s.telemetry.pageErrors);
    } catch(e) {
      check(`${prefix}: completes contract`,false,e.message);
    } finally {
      await page.screenshot({path:`${out}/form-${mode}.png`}).catch(()=>{});
      results.forms.push({mode,url:page.url(),telemetry:s.telemetry});
      // Pending route must be released even if an earlier assertion fails.
      s.fixtureGate.release();
      await finish(s,`form-${mode}`);
      check(`${prefix}: no unexpected fixture exceptions`,mode==='timeout' ||
        s.telemetry.fixtureErrors.length===0,s.telemetry.fixtureErrors);
    }
  }
}
