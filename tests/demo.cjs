(async () => {
const {chromium} = require('playwright');
const browser=await chromium.launch({headless:true,executablePath:process.env.PREVIEW_CHROME,args:['--no-sandbox']});
for(const width of [1440,390]){
 const p=await browser.newPage({viewport:{width,height:930}});const errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.goto(process.argv[2] || 'http://127.0.0.1:4863/');await p.locator('#attachment-picker').getByText('Campus-Planner.png',{exact:true}).waitFor();
 await p.locator('#notes').fill('Built a sample project dashboard with responsive filtering.');await p.locator('#attachment-picker').getByText('Campus-Planner.png',{exact:true}).click();
 await p.locator('#compose-form button[type=submit]').click();await p.locator('#editor textarea[aria-label="الكابشن الإنجليزي"]').waitFor();
 const caption=p.locator('#editor textarea[aria-label="الكابشن الإنجليزي"]');if(!(await caption.inputValue()).includes('sample project dashboard'))throw Error('Missing draft input');
 await caption.fill('A revised fictional portfolio draft.');await p.getByRole('button',{name:'احفظ التعديل',exact:true}).click();await p.getByRole('button',{name:'اعتمد المسودة',exact:true}).click();
 await p.getByRole('textbox',{name:'رابط البوست المنشور'}).fill('https://example.com/sample-post');await p.getByRole('button',{name:'سجّل النشر',exact:true}).click();await p.locator('#published').waitFor({state:'visible'});await p.getByText('A revised fictional portfolio draft.',{exact:true}).waitFor();
 await p.locator('nav [data-view="archive"]').click();await p.getByText('أرشيف الإنجازات',{exact:true}).last().waitFor();await p.locator('#scan').click();await p.locator('#categories').getByText('Workshop-Notes.txt',{exact:true}).first().waitFor();
 await p.locator('nav [data-view="profile"]').click();await p.locator('#profile-notes').fill('Sample student project and learning goals');await p.locator('#profile-form button[type=submit]').click();await p.getByRole('heading',{name:'Headline',exact:true}).waitFor();
 await p.locator('nav [data-view="connection"]').click();await p.getByRole('heading',{name:'ربط LinkedIn',exact:true}).waitFor();if(!await p.locator('#client-secret').isDisabled())throw Error('Live credentials enabled');

 if(await p.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1))throw Error('Overflow '+width);if(errors.length)throw Error(errors.join('; '));
 console.log('PASS',width,'archive, draft, save, approval, record, profile, connection');await p.close();
}
await browser.close();

})().catch(error => { console.error(error); process.exitCode=1; });
