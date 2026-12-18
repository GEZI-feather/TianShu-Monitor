const {chromium}=require("playwright"),path=require("path"),{pathToFileURL}=require("url");
(async()=>{
 const base=path.join(__dirname,"..");
 const b=await chromium.launch({executablePath:process.env.TS_BROWSER,headless:true});
 try{
 const p=await b.newPage({viewport:{width:1200,height:1040}});
 await p.goto(pathToFileURL(path.join(base,"台架接线图.html")).href);
 await p.evaluate(()=>document.fonts.ready);
 if(await p.locator("main").count()!==4)throw Error();
 await p.locator("main").first().screenshot({path:path.join(base,"ELRS接线.png")});
 await p.locator("main").nth(1).screenshot({path:path.join(base,"OpenHD接线.png")});
 await p.pdf({path:path.join(base,"台架接线图.pdf"),preferCSSPageSize:true,printBackground:true});
 }finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
