"use strict";
// Portfolio demonstration; all records are invented, isolated in this browser.
const demoKey="linkedin-agent-showcase-v2";
const demoCategories=["certificates","hackathons","competitions","projects","other"];
const demoExamples=[
 ["certificates","Machine-Learning-Certificate.png","Completed a fictional 24-hour machine learning course covering feature preparation, validation and evaluation."],
 ["certificates","Cloud-Fundamentals.txt","Sample cloud fundamentals learning record: compute, storage and deployment foundations."],
 ["certificates","Python-Workshop.txt","Practice certificate covering Python fundamentals, data structures and testing."],
 ["hackathons","Campus-Hackathon.png","Sample campus hackathon: an interdisciplinary team developed a prototype scheduling workflow."],
 ["hackathons","Sprint-Reflection.txt","The sample sprint included requirements discovery, API design and a prototype demonstration."],
 ["competitions","Innovation-Challenge.png","Fictional innovation challenge submission focused on practical data analysis and clear presentation."],
 ["competitions","Evaluation-Notes.txt","Demo evaluation notes emphasize evidence, reproducibility and transparent limitations."],
 ["projects","Campus-Planner.png","Demo campus planner project demonstrates task scheduling, category filtering and a responsive dashboard."],
 ["projects","Inventory-Dashboard.png","Demo inventory dashboard visualizes stock, low quantity indicators and sample reporting."],
 ["projects","Portfolio-README.md","Portfolio showcase includes a React interface, local sample data and accessible screens."],
 ["other","Learning-Journal.txt","Sample notes on communicating technical lessons and documenting progress."],
 ["other","Team-Feedback.txt","Fictional feedback highlights collaboration, testing and keeping a clear project scope."]
];
const demoNow=()=>new Date().toISOString();
const demoId=()=>crypto.randomUUID().replaceAll("-","");
const demoAsset=(kind,name)=>"archive/categories/"+kind+"/"+name;
function demoDraft(title,caption,category="projects",status="draft",files=[]){return {id:demoId(),title,caption,writing_category:category,tone:"balanced",length:"medium",hashtag_limit:3,author:"Demo author",status,files,available_files:files.slice(),recommended_files:files.slice(),version:1,updated_at:demoNow(),site_guides:["linkedin"],facts:[{source:"notes",quote:"Fictional portfolio demonstration record."}],review:"Sample draft for review. Confirm any real achievement details before use.",history:[]}}
function seedDemo(){
 const categories=Object.fromEntries(demoCategories.map(k=>[k,[]])),asset_meta={};
 for(const [kind,name,facts] of demoExamples){const path=demoAsset(kind,name);categories[kind].push(path);asset_meta[path]={facts,pii:[]};}
 return {categories,asset_meta,inbox:["archive/add/Workshop-Notes.txt","archive/add/Project-Reflection.md"],scan_error:null,drafts:[
 demoDraft("Campus Planner prototype","I completed a sample campus planning prototype focused on making everyday student workflows easier to organize.\n\nThe demo includes task scheduling, filtering and a responsive dashboard. This practice project helped illustrate the importance of clear interaction design and testing.\n\n#WebDevelopment #Learning #Portfolio","projects","draft",["Campus-Planner.png"]),
 demoDraft("Machine learning workshop","A fictional learning milestone: completed a practice workshop on feature preparation and model evaluation.\n\nThe main takeaway was the importance of separating training and validation data.\n\n#MachineLearning #Learning","certificates","approved",["Machine-Learning-Certificate.png"]),
 demoDraft("Campus Hackathon","A sample reflection on building a prototype collaboratively during a campus hackathon. The team practiced dividing responsibilities and communicating the scope clearly.","hackathons")
 ],posts:[{id:demoId(),title:"Sample learning milestone",caption:"A practice archive entry about documenting learning progress. This is illustrative demo content.",published_at:"2026-11-10T12:00:00Z",files:["Cloud-Fundamentals.txt"].filter(()=>false),folder:"demo/published",url:"#sample-post"}],preferences:{author_name:"Demo author",tone:"balanced",length:"medium",hashtag_limit:3},profile:{notes:"Learning software development, building sample dashboards and documenting technical work."},reminder:{due:true,days_since_post:4},uploads:{}};
}
let demoState;
try{demoState=JSON.parse(sessionStorage.getItem(demoKey)||"null")||seedDemo()}catch{demoState=seedDemo()}
const demoJobs={};
function demoSave(){try{sessionStorage.setItem(demoKey,JSON.stringify(demoState))}catch(e){throw Error("Demo storage is full. Remove large sample files or reset the session.")}}
function demoMedia(path){const file=path.split("/").at(-1);return demoState.uploads[file]||"/sample-media/"+encodeURIComponent(demoExamples.some(x=>x[1]===file)?file:"Campus-Planner.png");}
function demoComplete(result){const id=demoId();demoJobs[id]={state:"done",stage:"تمت المحاكاة",result};demoSave();return {job:id}}
function demoGetDraft(id){const draft=demoState.drafts.find(d=>d.id===id);if(!draft)throw Error("لم يتم العثور على المسودة");return draft;}
function demoHistory(draft,reason){draft.history.push({caption:draft.caption,title:draft.title,files:[...draft.files],updated_at:draft.updated_at,reason});draft.version++;draft.updated_at=demoNow();}
function demoClass(name){const n=name.toLowerCase();return /certificate|course|workshop/.test(n)?"certificates":/hackathon/.test(n)?"hackathons":/challenge|contest|competition/.test(n)?"competitions":/project|planner|dashboard|readme/.test(n)?"projects":"other"}
function demoText(data){
 let selectedFacts=(data.files||[]).map(x=>demoState.asset_meta[x]?.facts).filter(Boolean);
 const notes=String(data.notes||"").trim();
 const sentences=selectedFacts.length?selectedFacts:["This is a portfolio writing exercise based on the notes supplied for review."];
 const english=/^[\x00-\x7F\s]+$/.test(notes)&&notes;
 const body=[english?english:"A sample learning and project reflection.",...sentences.slice(0,data.length==="short"?1:3),"I am continuing to refine the work and document the lessons learned."];
 const tagCount=Math.min(3,Math.max(0,Number(data.hashtag_limit??3)));
 const links=String(data.links||"").split(/\s+/).filter(x=>/^https:\/\//.test(x));
 return [body.join("\n\n"),links.join("\n"),["#Learning","#Projects","#Development"].slice(0,tagCount).join(" ")].filter(Boolean).join("\n\n").slice(0,3000);
}
async function demoApi(path,data){
 const url=new URL(path,"http://demo.local"),route=url.pathname;
 if(route==="/state")return structuredClone(demoState);
 if(route==="/status")return {ready:true,model:"Browser demo · Gemma workflow"};
 if(route==="/linkedin/status")return {connected:false,expired:false};
 if(route==="/linkedin/connect"||route==="/linkedin/disconnect"||route==="/linkedin/publish")throw Error("ربط الحساب والنشر الحقيقي متاحان فقط في النسخة المحلية. المعاينة لا تحفظ أو تستخدم بيانات الربط.");
 if(route==="/job"){return demoJobs[url.searchParams.get("id")]||{state:"error",error:"Job not found"};}
 if(route==="/preferences"){demoState.preferences={...demoState.preferences,...data};demoSave();return {}}
 if(route==="/reminder/snooze"){demoState.reminder.due=false;demoSave();return {}}
 if(route==="/folder")throw Error("فولدرات الأرشيف المحلية متاحة داخل التطبيق الأصلي فقط.");
 if(route==="/pick-project")return {path:"Demo projects/Campus Planner"};
 if(route==="/asset/preview"){const path=url.searchParams.get("path");return {content:demoState.asset_meta[path]?.facts||"Sample preview only; original document extraction is performed locally."};}
 if(route==="/scan"){for(const path of demoState.inbox){const file=path.split("/").at(-1);const kind=demoClass(file);const target=demoAsset(kind,file);if(!demoState.categories[kind].includes(target))demoState.categories[kind].push(target);demoState.asset_meta[target]={facts:"Sample imported file: "+file+". Actual parsing requires the local application.",pii:[]};}demoState.inbox=[];return demoComplete({});}
 if(route==="/upload"){for(const f of data.files||[]){const name=f.name.split(/[\\/]/).at(-1);const kind=demoClass(name),path=demoAsset(kind,name);if(!demoState.categories[kind].includes(path))demoState.categories[kind].push(path);demoState.asset_meta[path]={facts:"Browser-staged sample file: "+name+". File extraction runs in the local app.",pii:[]};const ext=name.split(".").at(-1).toLowerCase();const mime={png:"image/png",jpg:"image/jpeg",jpeg:"image/jpeg",webp:"image/webp",gif:"image/gif"}[ext];if(mime&&f.data.length<750000)demoState.uploads[name]="data:"+mime+";base64,"+f.data;}return demoComplete({});}
 if(route==="/category"){const old=data.path;const target=demoAsset(data.category,old.split("/").at(-1));for(const k of demoCategories)demoState.categories[k]=demoState.categories[k].filter(x=>x!==old);demoState.categories[data.category].push(target);demoState.asset_meta[target]=demoState.asset_meta[old];delete demoState.asset_meta[old];return demoComplete(target);}
 if(route==="/asset/rescan")return demoComplete({});
 if(route==="/asset/delete"){for(const k of demoCategories)demoState.categories[k]=demoState.categories[k].filter(x=>x!==data.path);delete demoState.asset_meta[data.path];return demoComplete({});}
 if(route==="/draft"){const selected=(data.files||[]).filter(f=>/\.(png|jpe?g|webp|gif)$/i.test(f)).map(f=>f.split("/").at(-1));const kind=data.writing_category==="auto"?demoClass(String(data.project||data.notes)):(data.writing_category||"other");const title=data.project?data.project.split("/").at(-1):String(data.notes||"New sample draft").slice(0,65);const draft=demoDraft(title,demoText(data),kind,"draft",selected);draft.tone=data.tone;draft.length=data.length;draft.hashtag_limit=data.hashtag_limit;draft.author=data.author_name||"Demo author";draft.facts=(data.files||[]).map(f=>({source:"file "+f.split("/").at(-1),quote:demoState.asset_meta[f]?.facts||"Sample source"}));if(data.notes)draft.facts.unshift({source:"notes",quote:data.notes});demoState.drafts.unshift(draft);return demoComplete(draft);}
 if(route==="/save"||route==="/revise"||route==="/draft/restore"){const draft=demoGetDraft(data.id);const old=draft.history[data.history_index];demoHistory(draft,route==="/revise"?"Sample revision":route==="/draft/restore"?"Restored revision":"Saved changes");if(route==="/draft/restore"&&old){draft.title=old.title;draft.caption=old.caption;draft.files=old.files;}else{draft.title=data.title;draft.caption=data.caption;draft.files=data.files;if(route==="/revise"){draft.caption=draft.caption.split("\n\n").filter(Boolean).slice(0,data.length==="short"?2:4).join("\n\n");draft.tone=data.tone;draft.length=data.length;draft.hashtag_limit=data.hashtag_limit;draft.writing_category=data.writing_category;draft.review="Simulated revision. Check wording manually.";}}draft.status=data.approve?"approved":"draft";return demoComplete(draft);}
 if(route==="/draft/delete"){demoState.drafts=demoState.drafts.filter(d=>d.id!==data.id);return demoComplete({});}
 if(route==="/record"){const d=demoGetDraft(data.id);if(d.status!=="approved")throw Error("اعتمد المسودة أولًا.");d.status="published";demoState.posts.unshift({id:d.id,title:d.title,caption:d.caption,published_at:data.published_at?new Date(data.published_at).toISOString():demoNow(),folder:"demo/published/"+d.id,files:d.files,url:data.url});demoState.reminder={due:false,days_since_post:0};return demoComplete({});}
 if(route==="/profile"){demoState.profile={notes:data.notes,headline:"Software development learner | Project documentation and applied learning",about:"Sample profile draft for review. "+String(data.notes||"Explore technology projects and document practical lessons."),featured:data.include_published?demoState.posts.map(p=>p.title).join("\n"):"Add a project demo, a learning milestone and a technical case study."};return demoComplete(demoState.profile);}
 throw Error("هذه العملية تحتاج إلى التطبيق المحلي.");
}
