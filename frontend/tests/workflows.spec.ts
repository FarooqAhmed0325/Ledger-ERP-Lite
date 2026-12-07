import {test,expect} from '@playwright/test';
const email=process.env.LEDGER_TEST_EMAIL,password=process.env.LEDGER_TEST_PASSWORD;
test.beforeEach(async({page})=>{
 if(!email||!password)throw new Error('Set LEDGER_TEST_EMAIL and LEDGER_TEST_PASSWORD for an isolated demo owner before running browser tests.');
 await page.goto('/login/');await page.getByLabel('Email address').fill(email);await page.getByLabel('Password',{exact:true}).fill(password);
 await page.getByRole('button',{name:'Sign in',exact:true}).click();await expect(page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
});
test('all major screens load without a browser exception',async({page})=>{
 const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
 const routes=['/sales/','/purchases/','/inventory/','/masters/products/','/masters/customers/','/accounting/','/reports/','/reports/trial/','/approvals/','/team/','/audit/','/settings/','/security/','/notifications/','/help/','/documents/new/quote/','/documents/new/quick_sale/','/documents/new/journal/','/accounting/reconcile/','/imports/products/'];
 for(const route of routes){await page.goto(route);await expect(page.locator('.workspace h1')).not.toHaveText('Workspace');await expect(page.locator('.page-error')).toHaveCount(0);await expect(page.getByText('Opening your workspace…')).toHaveCount(0);}
 expect(errors).toEqual([]);
});
test('draft quotation can be created, edited and posted',async({page})=>{
 page.on('dialog',dialog=>dialog.accept());await page.goto('/documents/new/quote/');
 const party=page.locator('select[name="party"]');await party.selectOption({index:1});
 await page.locator('select[name="lines-0-product"]').selectOption({index:1});
 await page.locator('[name="lines-0-quantity"]').fill('2');await page.locator('[name="lines-0-unit_price"]').fill('150');
 await page.locator('[name="reference"]').fill('PLAYWRIGHT-QA');await page.getByRole('button',{name:'Save draft',exact:true}).click();
 await expect(page.locator('.badge.draft')).toBeVisible();await page.getByRole('link',{name:'Edit document',exact:true}).click();
 await page.locator('[name="notes"]').fill('Verified from the Next.js browser workflow.');await page.getByRole('button',{name:'Save draft',exact:true}).click();
 await expect(page.getByText('Verified from the Next.js browser workflow.')).toBeVisible();
 await page.getByRole('button',{name:'Post',exact:true}).click();await expect(page.locator('.badge.posted')).toBeVisible();
 await expect(page.getByRole('link',{name:'Create sales order',exact:true})).toBeVisible();
});
test('trial balance CSV downloads and mobile navigation works',async({page,isMobile})=>{
 if(isMobile){await page.getByRole('button',{name:'Open navigation'}).click();await expect(page.locator('.sidebar.open')).toBeVisible();}
 await page.goto('/reports/trial/');const pending=page.waitForEvent('download');await page.getByRole('link',{name:'Export CSV'}).click();const download=await pending;expect(download.suggestedFilename()).toMatch(/\.csv$/);
});
